from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
import zipfile

import openpyxl
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.audit import ImportTask
from app.repositories.import_task_repo import ImportTaskRepository
from app.services.excel_service import ExcelService
from app.tests.conftest import login_and_get_headers

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _build_xlsx(headers: list[str], rows: list[list]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "设备资产"
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_template_download_and_upload_validation(client: TestClient) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")
    viewer_headers = login_and_get_headers(client, "viewer", "Viewer@123456")

    # 1. 普通用户无导入/导出权限 -> 403
    assert client.get("/api/v1/import-export/template", headers=viewer_headers).status_code == 403
    assert client.post("/api/v1/import-export/export", headers=viewer_headers).status_code == 403

    # 2. 管理员下载标准模板
    tpl_resp = client.get("/api/v1/import-export/template", headers=admin_headers)
    assert tpl_resp.status_code == 200
    assert XLSX_MIME in tpl_resp.headers["content-type"]

    wb = openpyxl.load_workbook(BytesIO(tpl_resp.content))
    assert "设备资产导入模板" in wb.sheetnames
    assert "填表说明" in wb.sheetnames
    ws = wb["设备资产导入模板"]
    headers = [ws.cell(row=1, column=c).value for c in range(1, 6)]
    assert headers == ["设备名称*", "管理IP*", "设备厂商*", "设备型号*", "设备类型*"]

    # 3. 非 .xlsx 文件应被拦截 -> 400
    bad_ext = client.post(
        "/api/v1/import-export/preview",
        headers=admin_headers,
        files={"file": ("devices.csv", b"a,b,c\n1,2,3", "text/csv")},
    )
    assert bad_ext.status_code == 400
    assert bad_ext.json()["code"] == 40040

    # 4. 缺少必填表头应被拦截 -> 400
    missing_hdr_bytes = _build_xlsx(["设备名称", "管理IP"], [["SW01", "10.1.1.1"]])
    missing_hdr = client.post(
        "/api/v1/import-export/preview",
        headers=admin_headers,
        files={"file": ("bad_headers.xlsx", missing_hdr_bytes, XLSX_MIME)},
    )
    assert missing_hdr.status_code == 400
    assert missing_hdr.json()["code"] == 40048


def test_import_preview_and_strategies_reject_skip_update_and_error_report(
    client: TestClient,
) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")

    # 先通过 API 创建一台已有设备用于测试 DB 重复策略
    seed_resp = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json={
            "hostname": "EXIST-SW01",
            "management_ip": "10.88.0.1",
            "vendor": "Huawei",
            "model": "S5735",
            "device_type": "switch",
            "rack": "A01",
            "status": "in_use",
            "online_status": "online",
        },
    )
    assert seed_resp.status_code == 200
    existing_id = seed_resp.json()["data"]["id"]

    headers = [
        "设备名称*",
        "管理IP*",
        "设备厂商*",
        "设备型号*",
        "设备类型*",
        "所属机柜",
        "采购日期",
        "设备描述",
    ]
    rows = [
        # Row 2: 正常新设备
        ["NEW-SW01", "10.88.0.10", "H3C", "S6850", "switch", "B01", "2026-01-15", "新建汇聚交换机"],
        # Row 3: 与数据库重复 (hostname + ip 命中 EXIST-SW01)
        ["EXIST-SW01", "10.88.0.1", "Huawei", "S5735", "switch", "Z99", "2026-02-01", "更新后机柜"],
        # Row 4: 非法 IP 地址
        ["BAD-IP-SW", "300.1.1.1", "Cisco", "C9300", "switch", "C01", "2026-01-01", "非法IP行"],
        # Row 5: 文件内部与 Row 2 主机名重复
        ["NEW-SW01", "10.88.0.11", "Ruijie", "S2910", "switch", "C02", "2026-01-01", "文件内重复行"],
    ]
    excel_bytes = _build_xlsx(headers, rows)

    # ---- 场景 A：预检查（不写入数据库）+ reject 策略整批拒绝 ----
    prev_a = client.post(
        "/api/v1/import-export/preview",
        headers=admin_headers,
        files={"file": ("batch_a.xlsx", excel_bytes, XLSX_MIME)},
    )
    assert prev_a.status_code == 200, prev_a.text
    p_data = prev_a.json()["data"]
    assert p_data["total_rows"] == 4
    assert p_data["valid_rows"] == 1
    assert p_data["duplicate_rows"] == 1
    assert p_data["invalid_rows"] == 2
    assert len(p_data["errors"]) >= 3

    # 确认预检查阶段没有写入 NEW-SW01
    list_after_preview = client.get("/api/v1/devices?hostname=NEW-SW01", headers=admin_headers)
    assert list_after_preview.json()["data"]["total"] == 0

    # 执行 reject 确认 -> 整批拒绝，不入库
    confirm_reject = client.post(
        "/api/v1/import-export/confirm",
        headers=admin_headers,
        json={"task_no": p_data["task_no"], "duplicate_strategy": "reject"},
    )
    assert confirm_reject.status_code == 200
    r_data = confirm_reject.json()["data"]
    assert r_data["status"] == "failed"
    assert r_data["created_rows"] == 0
    assert r_data["has_error_report"] is True

    # 下载错误报告 .xlsx 验证内容
    err_rep = client.get(
        f"/api/v1/import-export/tasks/{p_data['task_no']}/error-report",
        headers=admin_headers,
    )
    assert err_rep.status_code == 200
    err_wb = openpyxl.load_workbook(BytesIO(err_rep.content))
    err_ws = err_wb.active
    assert err_ws.max_row >= 4  # 至少 1 行表头 + 3 条错误

    # ---- 场景 B：skip 策略（跳过 DB 重复，仅新增合法行）----
    prev_b = client.post(
        "/api/v1/import-export/preview",
        headers=admin_headers,
        files={"file": ("batch_b.xlsx", excel_bytes, XLSX_MIME)},
    )
    task_b = prev_b.json()["data"]["task_no"]

    confirm_skip = client.post(
        "/api/v1/import-export/confirm",
        headers=admin_headers,
        json={"task_no": task_b, "duplicate_strategy": "skip"},
    )
    assert confirm_skip.status_code == 200
    s_data = confirm_skip.json()["data"]
    assert s_data["status"] == "completed"
    assert s_data["created_rows"] == 1
    assert s_data["skipped_rows"] == 1
    assert s_data["failed_rows"] == 2

    # 确认 EXIST-SW01 未被覆盖
    exist_dev = client.get(f"/api/v1/devices/{existing_id}", headers=admin_headers).json()["data"]
    assert exist_dev["rack"] == "A01"

    # ---- 场景 C：update 策略（覆盖更新已有设备并递增乐观锁 version）----
    update_rows = [
        ["EXIST-SW01", "10.88.0.1", "Huawei", "S5735", "switch", "Z99", "2026-02-01", "覆盖更新后描述"],
    ]
    prev_c = client.post(
        "/api/v1/import-export/preview",
        headers=admin_headers,
        files={"file": ("batch_c.xlsx", _build_xlsx(headers, update_rows), XLSX_MIME)},
    )
    task_c = prev_c.json()["data"]["task_no"]

    confirm_upd = client.post(
        "/api/v1/import-export/confirm",
        headers=admin_headers,
        json={"task_no": task_c, "duplicate_strategy": "update", "change_reason": "盘点更新机柜"},
    )
    assert confirm_upd.status_code == 200
    u_data = confirm_upd.json()["data"]
    assert u_data["updated_rows"] == 1
    assert u_data["created_rows"] == 0

    exist_after = client.get(f"/api/v1/devices/{existing_id}", headers=admin_headers).json()["data"]
    assert exist_after["rack"] == "Z99"
    assert exist_after["version"] == 2

    # 查询任务列表与详情接口
    tasks_resp = client.get("/api/v1/import-export/tasks", headers=admin_headers)
    assert tasks_resp.status_code == 200
    assert tasks_resp.json()["data"]["total"] == 3

    task_detail = client.get(f"/api/v1/import-export/tasks/{task_c}", headers=admin_headers)
    assert task_detail.status_code == 200
    assert task_detail.json()["data"]["import_mode"] == "update"


def test_export_filtering_formatting_and_formula_injection_protection(
    client: TestClient,
) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")

    # 写入两台设备，其中一台 description 包含恶意公式注入载荷
    client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json={
            "hostname": "EXP-HW-01",
            "management_ip": "10.99.0.1",
            "vendor": "Huawei",
            "model": "CE6865",
            "device_type": "switch",
            "region": "华南区",
            "status": "in_use",
            "purchase_date": "2025-10-01",
            "description": "=CMD|' /C calc'!A0",
        },
    )
    client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json={
            "hostname": "EXP-CS-01",
            "management_ip": "10.99.0.2",
            "vendor": "Cisco",
            "model": "ASR1001-X",
            "device_type": "router",
            "region": "华东区",
            "status": "maintenance",
            "description": "+SUM(A1:A5)",
        },
    )

    # 1. 按厂商和区域筛选导出
    exp_resp = client.post(
        "/api/v1/import-export/export",
        headers=admin_headers,
        json={"vendor": "Huawei", "region": "华南区"},
    )
    assert exp_resp.status_code == 200
    assert XLSX_MIME in exp_resp.headers["content-type"]

    wb = openpyxl.load_workbook(BytesIO(exp_resp.content))
    ws = wb.active
    assert ws.max_row == 2  # 1 行中文表头 + 1 条匹配设备

    header_row = [ws.cell(row=1, column=c).value for c in range(1, ws.max_column + 1)]
    assert "设备名称" in header_row
    assert "管理IP" in header_row
    assert "采购日期" in header_row
    assert "password" not in [str(h).lower() for h in header_row]

    desc_col = header_row.index("设备描述") + 1
    pdate_col = header_row.index("采购日期") + 1

    # 验证公式注入已被前置单引号中和
    assert ws.cell(row=2, column=desc_col).value == "'=CMD|' /C calc'!A0"
    # 验证日期格式设置正确
    assert ws.cell(row=2, column=pdate_col).number_format == "yyyy-mm-dd"

    # 2. 导出全部数据
    exp_all = client.post("/api/v1/import-export/export", headers=admin_headers, json={})
    assert exp_all.status_code == 200
    wb_all = openpyxl.load_workbook(BytesIO(exp_all.content))
    ws_all = wb_all.active
    assert ws_all.max_row == 3  # 1 行表头 + 2 台设备


def test_import_task_operator_isolation_and_manage_all_permission(client: TestClient) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")

    perms = client.get("/api/v1/roles/permissions", headers=admin_headers).json()["data"]
    perm_id_map = {p["code"]: p["id"] for p in perms}
    assert "import:manage_all" in perm_id_map

    # 创建仅含 device:import 的角色与含 import:manage_all 的角色
    role_imp = client.post(
        "/api/v1/roles",
        headers=admin_headers,
        json={
            "code": "only_importer",
            "name": "普通导入员",
            "permission_ids": [perm_id_map["device:import"], perm_id_map["device:read"]],
        },
    ).json()["data"]["id"]

    role_mgr = client.post(
        "/api/v1/roles",
        headers=admin_headers,
        json={
            "code": "import_manager",
            "name": "导入任务主管",
            "permission_ids": [
                perm_id_map["device:import"],
                perm_id_map["import:manage_all"],
                perm_id_map["device:read"],
            ],
        },
    ).json()["data"]["id"]

    for uname, rname, rid in [
        ("imp_user_a", "导入员A", role_imp),
        ("imp_user_b", "导入员B", role_imp),
        ("imp_mgr", "导入主管", role_mgr),
    ]:
        r = client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "username": uname,
                "password": "ImpUser@12345",
                "real_name": rname,
                "role_ids": [rid],
            },
        )
        assert r.status_code == 200, r.text

    headers_a = login_and_get_headers(client, "imp_user_a", "ImpUser@12345")
    headers_b = login_and_get_headers(client, "imp_user_b", "ImpUser@12345")
    headers_mgr = login_and_get_headers(client, "imp_mgr", "ImpUser@12345")

    # 导入员 A 上传预检（含 1 条错误以便测试错误报告权限隔离）
    excel_bytes = _build_xlsx(
        ["设备名称*", "管理IP*", "设备厂商*", "设备型号*", "设备类型*"],
        [
            ["ISO-SW01", "10.77.0.1", "Huawei", "S5735", "switch"],
            ["ISO-BAD", "999.1.1.1", "Huawei", "S5735", "switch"],
        ],
    )
    prev_a = client.post(
        "/api/v1/import-export/preview",
        headers=headers_a,
        files={"file": ("iso_a.xlsx", excel_bytes, XLSX_MIME)},
    )
    assert prev_a.status_code == 200
    task_no = prev_a.json()["data"]["task_no"]

    # 导入员 B 无法看到、查看详情、下载错误报告或确认导入员 A 的任务
    list_b = client.get("/api/v1/import-export/tasks", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json()["data"]["total"] == 0
    assert client.get(f"/api/v1/import-export/tasks/{task_no}", headers=headers_b).status_code == 403
    assert (
        client.get(f"/api/v1/import-export/tasks/{task_no}/error-report", headers=headers_b).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/import-export/confirm",
            headers=headers_b,
            json={"task_no": task_no, "duplicate_strategy": "skip"},
        ).status_code
        == 403
    )

    # 拥有 import:manage_all 的主管可以查看任务列表、详情并下载错误报告
    list_mgr = client.get("/api/v1/import-export/tasks", headers=headers_mgr)
    assert list_mgr.status_code == 200
    assert list_mgr.json()["data"]["total"] == 1
    assert client.get(f"/api/v1/import-export/tasks/{task_no}", headers=headers_mgr).status_code == 200
    assert (
        client.get(f"/api/v1/import-export/tasks/{task_no}/error-report", headers=headers_mgr).status_code
        == 200
    )


def test_import_atomic_processing_lock_and_staging_expiration(
    client: TestClient, db_session: Session
) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")
    valid_bytes = _build_xlsx(
        ["设备名称*", "管理IP*", "设备厂商*", "设备型号*", "设备类型*"],
        [["ATOM-SW01", "10.78.0.1", "H3C", "S6850", "switch"]],
    )

    # 1. 原子状态抢占保护：已处于 processing 时拒绝并发确认 (409)
    prev1 = client.post(
        "/api/v1/import-export/preview",
        headers=admin_headers,
        files={"file": ("atom1.xlsx", valid_bytes, XLSX_MIME)},
    )
    assert prev1.status_code == 200
    task_no1 = prev1.json()["data"]["task_no"]

    repo = ImportTaskRepository(db_session)
    assert repo.claim_for_processing(task_no1, "skip") == 1
    db_session.commit()
    assert repo.claim_for_processing(task_no1, "skip") == 0

    dup_confirm = client.post(
        "/api/v1/import-export/confirm",
        headers=admin_headers,
        json={"task_no": task_no1, "duplicate_strategy": "skip"},
    )
    assert dup_confirm.status_code == 409

    # 2. 暂存过期拦截：超过 expires_at 后确认应返回 40050 并标记 expired + 清空 staging_data
    prev2 = client.post(
        "/api/v1/import-export/preview",
        headers=admin_headers,
        files={"file": ("atom2.xlsx", valid_bytes, XLSX_MIME)},
    )
    task_no2 = prev2.json()["data"]["task_no"]
    task2 = db_session.query(ImportTask).filter(ImportTask.task_no == task_no2).one()
    task2.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db_session.commit()

    expired_resp = client.post(
        "/api/v1/import-export/confirm",
        headers=admin_headers,
        json={"task_no": task_no2, "duplicate_strategy": "skip"},
    )
    assert expired_resp.status_code == 400
    assert expired_resp.json()["code"] == 40050

    db_session.refresh(task2)
    assert task2.status == "expired"
    assert task2.staging_data is None

    # 3. 批量过期清理机制验证
    prev3 = client.post(
        "/api/v1/import-export/preview",
        headers=admin_headers,
        files={"file": ("atom3.xlsx", valid_bytes, XLSX_MIME)},
    )
    task_no3 = prev3.json()["data"]["task_no"]
    task3 = db_session.query(ImportTask).filter(ImportTask.task_no == task_no3).one()
    task3.expires_at = datetime.now(timezone.utc) - timedelta(hours=2)
    db_session.commit()

    cleaned = ExcelService(db_session).cleanup_expired_tasks()
    assert cleaned >= 1
    db_session.refresh(task3)
    assert task3.status == "expired"
    assert task3.staging_data is None


def test_import_upload_guards_and_cursor_streaming_export(
    client: TestClient, monkeypatch
) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")

    # 1. 非法/损坏的 ZIP 结构 -> 400 (code=40043)
    bad_zip = client.post(
        "/api/v1/import-export/preview",
        headers=admin_headers,
        files={"file": ("corrupt.xlsx", b"not-a-valid-zip-content", XLSX_MIME)},
    )
    assert bad_zip.status_code == 400
    assert bad_zip.json()["code"] == 40043

    # 2. ZIP 路径遍历载荷 -> 400 (code=40043)
    traversal_buf = BytesIO()
    with zipfile.ZipFile(traversal_buf, "w") as zf:
        zf.writestr("../evil.xml", "<x/>")
    trav_resp = client.post(
        "/api/v1/import-export/preview",
        headers=admin_headers,
        files={"file": ("traversal.xlsx", traversal_buf.getvalue(), XLSX_MIME)},
    )
    assert trav_resp.status_code == 400
    assert trav_resp.json()["code"] == 40043

    # 3. 分块大小限制：临时调低限制触发 413 (code=40042)
    monkeypatch.setattr(settings, "EXCEL_MAX_FILE_SIZE_MB", 1)
    oversized = b"A" * (1024 * 1024 + 128)
    too_large = client.post(
        "/api/v1/import-export/preview",
        headers=admin_headers,
        files={"file": ("huge.xlsx", oversized, XLSX_MIME)},
    )
    assert too_large.status_code == 413
    assert too_large.json()["code"] == 40042

    # 4. 游标分批流式导出：写入 5 台设备并将批次大小设为 2，验证跨批次完整导出
    for i in range(1, 6):
        r = client.post(
            "/api/v1/devices",
            headers=admin_headers,
            json={
                "hostname": f"CURSOR-SW0{i}",
                "management_ip": f"10.66.0.{i}",
                "vendor": "Huawei",
                "model": "S5735",
                "device_type": "switch",
            },
        )
        assert r.status_code == 200

    monkeypatch.setattr(settings, "EXCEL_EXPORT_BATCH_SIZE", 2)
    exp_resp = client.post("/api/v1/import-export/export", headers=admin_headers, json={})
    assert exp_resp.status_code == 200
    wb = openpyxl.load_workbook(BytesIO(exp_resp.content))
    ws = wb.active
    assert ws.max_row == 6  # 1 表头 + 5 台设备
    exported_hosts = [ws.cell(row=r, column=1).value for r in range(2, 7)]
    assert exported_hosts == [f"CURSOR-SW0{i}" for i in range(5, 0, -1)]
