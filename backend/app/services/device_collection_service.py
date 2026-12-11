from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.collectors import (
    CollectionAuthError,
    CollectionConfigError,
    CollectionConnectionError,
    CollectionParseError,
    CollectionResult,
    CollectionTimeoutError,
    CollectorFactory,
    CollectorTarget,
    DecryptedCredentials,
)
from app.core.config import settings
from app.core.device_lock import device_collection_lock
from app.core.exception_handlers import NotFoundException
from app.core.security import credential_cipher
from app.models.audit import AssetChangeLog
from app.models.collection_job import DeviceCollectionJob
from app.models.collection_schedule import DeviceCollectionSchedule
from app.models.credential import DeviceCredential
from app.models.device import NetworkDevice
from app.models.device_metric import DeviceMetric
from app.repositories.collection_job_repo import CollectionJobRepository
from app.repositories.device_collection_repo import DeviceCollectionRepository
from app.schemas.device_collection import CollectionOverviewResponse

logger = logging.getLogger("netops.services.device_collection")

AUTO_UPDATABLE_ASSET_FIELDS: tuple[str, ...] = (
    "model",
    "software_version",
    "serial_number",
    "hardware_version",
)


class DeviceCollectionService:
    """核心设备自动采集执行服务（仅在独立 Worker 或受控后台上下文中执行采集与凭据解密）"""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = DeviceCollectionRepository(db)
        self.job_repo = CollectionJobRepository(db)

    @staticmethod
    def _decrypt_credentials(cred: DeviceCredential | None) -> DecryptedCredentials | None:
        if not cred:
            return None
        snmp_v3_auth: dict[str, Any] | None = None
        if cred.snmp_v3_auth_encrypted:
            raw_v3 = credential_cipher.decrypt(cred.snmp_v3_auth_encrypted)
            if raw_v3:
                try:
                    snmp_v3_auth = json.loads(raw_v3)
                except json.JSONDecodeError:
                    snmp_v3_auth = None
        return DecryptedCredentials(
            auth_type=cred.auth_type,
            username=cred.username,
            password=credential_cipher.decrypt(cred.password_encrypted),
            enable_secret=credential_cipher.decrypt(cred.enable_secret_encrypted),
            ssh_private_key=credential_cipher.decrypt(cred.ssh_private_key_encrypted),
            snmp_community=credential_cipher.decrypt(cred.snmp_community_encrypted),
            snmp_v3_auth=snmp_v3_auth,
        )

    def _build_target(
        self,
        device: NetworkDevice,
        *,
        collection_method: str,
        timeout_seconds: int,
        retry_times: int,
    ) -> CollectorTarget:
        cred = self.repo.get_credential(device.credential_id) if device.credential_id else None
        decrypted = self._decrypt_credentials(cred)
        effective_method = (
            collection_method
            if collection_method and collection_method != "auto"
            else (device.collection_method or "auto")
        )
        return CollectorTarget(
            device_id=device.id,
            hostname=device.hostname,
            management_ip=device.management_ip,
            vendor=device.vendor,
            management_protocol=device.management_protocol,
            management_port=device.management_port,
            automation_platform=device.automation_platform,
            model=device.model,
            software_version=device.software_version,
            collection_method=effective_method,
            credentials=decrypted,
            connect_timeout=min(settings.COLLECTION_CONNECT_TIMEOUT, timeout_seconds),
            read_timeout=min(settings.COLLECTION_READ_TIMEOUT, timeout_seconds),
            device_timeout=timeout_seconds,
            retry_times=retry_times,
        )

    def _apply_collection_result(
        self,
        device: NetworkDevice,
        result: CollectionResult,
        *,
        operator_name: str = "自动采集",
    ) -> None:
        """
        将标准化采集结果安全写回数据库：
        1. 运行指标（CPU/内存/在线状态/采集时间与状态）定向更新，不触碰 updated_at 与乐观锁 version。
        2. 资产字段（型号/软件版本/序列号/硬件版本）仅在非空且未被人工(manual)锁定时，走乐观锁更新并写入变更审计。
        3. 采集失败或缺失值绝不覆盖/清空历史有效指标或资产信息。
        """
        runtime_values: dict[str, Any] = {
            "collection_status": result.collection_status,
            "collection_error": result.error_message,
        }

        if result.online_status in ("online", "offline"):
            runtime_values["online_status"] = result.online_status
        elif result.online_status == "unknown" and not device.online_status:
            runtime_values["online_status"] = "unknown"

        if result.online_status == "online":
            runtime_values["last_seen_at"] = result.collected_at

        if result.collection_status in ("success", "partial"):
            runtime_values["last_collection_at"] = result.collected_at
            if result.cpu_usage is not None:
                runtime_values["cpu_usage"] = result.cpu_usage
            if result.memory_usage is not None:
                runtime_values["memory_usage"] = result.memory_usage

        self.repo.update_runtime_metrics_only(device.id, runtime_values)

        # 仅在成功/部分成功时尝试更新资产核心字段
        if result.collection_status in ("success", "partial"):
            current_sources = dict(device.field_sources or {})
            allow_overwrite_manual = settings.COLLECTION_ALLOW_OVERWRITE_MANUAL_ASSET
            asset_updates: dict[str, Any] = {}
            before_diff: dict[str, Any] = {}
            after_diff: dict[str, Any] = {}

            for field in AUTO_UPDATABLE_ASSET_FIELDS:
                new_val = getattr(result, field, None)
                if not new_val or not str(new_val).strip():
                    continue
                cleaned_val = str(new_val).strip()
                old_val = getattr(device, field, None)

                # 若已有人工确认值且未开启覆盖策略，则跳过覆盖
                if (
                    old_val
                    and current_sources.get(field) == "manual"
                    and not allow_overwrite_manual
                ):
                    continue

                if old_val != cleaned_val:
                    asset_updates[field] = cleaned_val
                    before_diff[field] = old_val
                    after_diff[field] = cleaned_val
                    current_sources[field] = "auto"

            if asset_updates:
                asset_updates["field_sources"] = current_sources
                updated_rows = self.repo.update_asset_fields_with_optimistic_lock(
                    device_id=device.id,
                    expected_version=device.version,
                    values=asset_updates,
                )
                if updated_rows == 1:
                    self.repo.add_change_log(
                        AssetChangeLog(
                            device_id=device.id,
                            device_hostname=device.hostname,
                            device_ip=device.management_ip,
                            change_type="UPDATE",
                            changed_fields=list(after_diff.keys()),
                            before_data=before_diff,
                            after_data=after_diff,
                            change_reason=f"设备自动采集同步 ({result.collection_method})",
                            operator_id=None,
                            operator_name=operator_name,
                        )
                    )

        # 写入性能历史记录
        effective_online = runtime_values.get("online_status", device.online_status or "unknown")
        self.repo.add_metric(
            DeviceMetric(
                device_id=device.id,
                cpu_usage=result.cpu_usage,
                memory_usage=result.memory_usage,
                online_status=effective_online,
                collected_at=result.collected_at,
                collection_method=result.collection_method,
                collection_status=result.collection_status,
            )
        )

    def collect_device(
        self,
        device_id: int,
        *,
        collection_method: str = "auto",
        timeout_seconds: int = 60,
        retry_times: int = 1,
        job_id: int | None = None,
        operator_name: str = "自动采集",
    ) -> CollectionResult:
        """执行单台设备采集（含设备级互斥锁、重试、结果落库与任务明细更新）"""
        start_ts = time.perf_counter()
        device = self.repo.get_active_device(device_id)
        if not device:
            raise NotFoundException(f"网络设备不存在或已删除 (id={device_id})")

        # 检查所属批次任务是否已取消
        if job_id is not None:
            job = self.job_repo.get_job_by_id(job_id)
            if job and job.status == "cancelled":
                item = self.job_repo.get_job_item(job_id, device_id)
                if item and item.status in ("pending", "running"):
                    item.status = "cancelled"
                    item.error_type = "cancelled"
                    item.error_message = "任务已取消，跳过执行"
                    self.job_repo.recompute_job_progress(job_id)
                    self.db.commit()
                return CollectionResult(
                    online_status=device.online_status,
                    collection_status="failed",
                    collection_method=collection_method,
                    error_type="cancelled",
                    error_message="任务已取消",
                )

        # 设备级互斥锁：防止同一设备并发采集
        lock_token = device_collection_lock.acquire(device_id)
        if not lock_token:
            duration_ms = int((time.perf_counter() - start_ts) * 1000)
            result = CollectionResult(
                online_status=device.online_status,
                collection_status="failed",
                collection_method=collection_method,
                error_type="locked",
                error_message="该设备正在被其他采集任务执行中，已跳过防重",
            )
            if job_id is not None:
                item = self.job_repo.get_job_item(job_id, device_id)
                if item:
                    item.status = "skipped"
                    item.error_type = "locked"
                    item.error_message = result.error_message
                    item.duration_ms = duration_ms
                    item.collected_at = result.collected_at
                    self.job_repo.recompute_job_progress(job_id)
                    self.db.commit()
            return result

        try:
            # 标记明细为 running
            if job_id is not None:
                item = self.job_repo.get_job_item(job_id, device_id)
                if item:
                    item.status = "running"
                    self.job_repo.recompute_job_progress(job_id)
                    self.db.commit()

            target = self._build_target(
                device,
                collection_method=collection_method,
                timeout_seconds=timeout_seconds,
                retry_times=retry_times,
            )
            collector, resolved_method = CollectorFactory.resolve(target)
            target.collection_method = resolved_method

            result: CollectionResult | None = None
            last_exc: Exception | None = None
            attempts = max(1, retry_times + 1)

            for attempt in range(attempts):
                try:
                    result = collector.collect(target)
                    break
                except (CollectionTimeoutError, CollectionConnectionError) as exc:
                    last_exc = exc
                    if attempt < attempts - 1:
                        time.sleep(min(2 * (attempt + 1), 5))
                except (CollectionAuthError, CollectionConfigError, CollectionParseError) as exc:
                    # 认证/配置/解析异常无需重试
                    last_exc = exc
                    break
                except Exception as exc:
                    last_exc = exc
                    break

            if result is None:
                now = datetime.now(timezone.utc)
                if isinstance(last_exc, CollectionAuthError):
                    # 认证失败不能直接判定离线
                    result = CollectionResult(
                        online_status=device.online_status if device.online_status == "online" else "unknown",
                        collection_status="failed",
                        collection_method=resolved_method,
                        collected_at=now,
                        error_type="auth_failed",
                        error_message=str(last_exc),
                    )
                elif isinstance(last_exc, CollectionConfigError):
                    result = CollectionResult(
                        online_status=device.online_status or "unknown",
                        collection_status="failed",
                        collection_method=resolved_method,
                        collected_at=now,
                        error_type="config_invalid",
                        error_message=str(last_exc),
                    )
                elif isinstance(last_exc, (CollectionTimeoutError, CollectionConnectionError)):
                    # 网络层连接均超时/不可达 -> 判定离线
                    result = CollectionResult(
                        online_status="offline",
                        collection_status="failed",
                        collection_method=resolved_method,
                        collected_at=now,
                        error_type=getattr(last_exc, "error_type", "connection_failed"),
                        error_message=str(last_exc),
                    )
                else:
                    result = CollectionResult(
                        online_status=device.online_status or "unknown",
                        collection_status="failed",
                        collection_method=resolved_method,
                        collected_at=now,
                        error_type="unexpected_error",
                        error_message=f"采集异常 ({type(last_exc).__name__})",
                    )

            duration_ms = int((time.perf_counter() - start_ts) * 1000)

            # 落库采集结果、历史指标与任务明细
            self._apply_collection_result(device, result, operator_name=operator_name)
            if job_id is not None:
                item = self.job_repo.get_job_item(job_id, device_id)
                if item:
                    item.collection_method = result.collection_method
                    item.status = result.collection_status
                    item.cpu_usage = result.cpu_usage
                    item.memory_usage = result.memory_usage
                    item.online_status = result.online_status
                    item.duration_ms = duration_ms
                    item.error_type = result.error_type
                    item.error_message = result.error_message
                    item.collected_at = result.collected_at
                self.job_repo.recompute_job_progress(job_id)

            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise
        finally:
            device_collection_lock.release(device_id, lock_token)

    def get_overview(self) -> CollectionOverviewResponse:
        active_filter = NetworkDevice.is_deleted.is_(False)
        total = int(self.db.scalar(select(func.count(NetworkDevice.id)).where(active_filter)) or 0)
        online = int(
            self.db.scalar(
                select(func.count(NetworkDevice.id)).where(
                    active_filter, NetworkDevice.online_status == "online"
                )
            )
            or 0
        )
        offline = int(
            self.db.scalar(
                select(func.count(NetworkDevice.id)).where(
                    active_filter, NetworkDevice.online_status == "offline"
                )
            )
            or 0
        )
        unknown = max(total - online - offline, 0)

        last_success = int(
            self.db.scalar(
                select(func.count(NetworkDevice.id)).where(
                    active_filter, NetworkDevice.collection_status.in_(["success", "partial"])
                )
            )
            or 0
        )
        last_failed = int(
            self.db.scalar(
                select(func.count(NetworkDevice.id)).where(
                    active_filter, NetworkDevice.collection_status == "failed"
                )
            )
            or 0
        )
        never_collected = int(
            self.db.scalar(
                select(func.count(NetworkDevice.id)).where(
                    active_filter, NetworkDevice.collection_status == "never"
                )
            )
            or 0
        )
        high_cpu = int(
            self.db.scalar(
                select(func.count(NetworkDevice.id)).where(
                    active_filter,
                    NetworkDevice.cpu_usage.is_not(None),
                    NetworkDevice.cpu_usage >= settings.COLLECTION_CPU_CRITICAL_THRESHOLD,
                )
            )
            or 0
        )
        high_mem = int(
            self.db.scalar(
                select(func.count(NetworkDevice.id)).where(
                    active_filter,
                    NetworkDevice.memory_usage.is_not(None),
                    NetworkDevice.memory_usage >= settings.COLLECTION_MEM_CRITICAL_THRESHOLD,
                )
            )
            or 0
        )
        running_jobs = int(
            self.db.scalar(
                select(func.count(DeviceCollectionJob.id)).where(
                    DeviceCollectionJob.status.in_(["pending", "running"])
                )
            )
            or 0
        )
        enabled_schedules = int(
            self.db.scalar(
                select(func.count(DeviceCollectionSchedule.id)).where(
                    DeviceCollectionSchedule.enabled.is_(True)
                )
            )
            or 0
        )

        return CollectionOverviewResponse(
            total_devices=total,
            online_devices=online,
            offline_devices=offline,
            unknown_devices=unknown,
            last_success_devices=last_success,
            last_failed_devices=last_failed,
            never_collected_devices=never_collected,
            high_cpu_devices=high_cpu,
            high_memory_devices=high_mem,
            running_jobs=running_jobs,
            enabled_schedules=enabled_schedules,
            cpu_warn_threshold=settings.COLLECTION_CPU_WARN_THRESHOLD,
            cpu_critical_threshold=settings.COLLECTION_CPU_CRITICAL_THRESHOLD,
            mem_warn_threshold=settings.COLLECTION_MEM_WARN_THRESHOLD,
            mem_critical_threshold=settings.COLLECTION_MEM_CRITICAL_THRESHOLD,
        )

    def list_device_history(
        self,
        device_id: int,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        collection_status: str | None = None,
        page: int = 1,
        page_size: int = 100,
    ) -> tuple[list[DeviceMetric], int]:
        if not self.repo.get_active_device(device_id):
            raise NotFoundException(f"网络设备不存在 (id={device_id})")
        return self.repo.list_device_metrics(
            device_id,
            start_time=start_time,
            end_time=end_time,
            collection_status=collection_status,
            page=page,
            page_size=page_size,
        )

    def cleanup_expired_metrics(self, retention_days: int | None = None) -> int:
        days = retention_days or settings.COLLECTION_METRIC_RETENTION_DAYS
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        deleted = self.repo.delete_metrics_before(cutoff)
        self.db.commit()
        return deleted
