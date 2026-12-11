from __future__ import annotations

from io import BytesIO

import openpyxl
from fastapi.testclient import TestClient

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
