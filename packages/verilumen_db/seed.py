"""
Idempotent Seeder for Verilumen ATE Database
-------------------------------------------
Populates baseline semiconductor manufacturing hierarchy, KPIs, test limits,
events, and equipment assets if the database is uninitialized.
"""

from __future__ import annotations
import datetime
import random
import uuid
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import (
    Die,
    EquipmentAsset,
    EquipmentHealthHistory,
    KPIDefinition,
    KPIMeasurement,
    Lot,
    Site,
    Tester,
    TestFloorEvent,
    DTLRecommendation,
    User,
    Wafer,
)


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def generate_die_grid(wafer_id: str, lot_id: str, site_id: str, total_dies: int = 196) -> List[Die]:
    """Generates a realistic circular wafer map."""
    dies: List[Die] = []
    size = int(total_dies ** 0.5)
    center = size / 2

    for row in range(size):
        for col in range(size):
            dist = ((row - center) ** 2 + (col - center) ** 2) ** 0.5
            if dist > center:
                continue

            rand = random.random()
            if rand > 0.15:
                res = "pass"
                h_bin = 1
                s_bin = 1
                fail_code = None
            elif rand > 0.08:
                res = "retest"
                h_bin = 2
                s_bin = 12
                fail_code = "MARGINAL_TIMING"
            elif rand > 0.03:
                res = "fail"
                h_bin = 5
                s_bin = 25
                fail_code = "FREQ_MARGIN"
            else:
                res = "reclass"
                h_bin = 3
                s_bin = 18
                fail_code = "VDD_MIN_WALL"

            die_label = f"DIE-{row:02d}-{col:02d}"
            vdd = round(0.75 + random.uniform(-0.05, 0.20), 4)
            fmax = round(1.8 + random.uniform(0.1, 0.6), 3)

            dies.append(
                Die(
                    die_uid=str(uuid.uuid4()),
                    wafer_id=wafer_id,
                    lot_id=lot_id,
                    site_id=site_id,
                    tester_id="ADV-93K-01",
                    test_site_num=1,
                    die_label=die_label,
                    x_coord=col,
                    y_coord=row,
                    result=res,
                    hard_bin=h_bin,
                    soft_bin=s_bin,
                    fail_code=fail_code,
                    test_time_ms=float(random.randint(45, 120)),
                    confidence_score=round(random.uniform(0.85, 0.99), 2),
                    vdd_v=vdd,
                    fmax_ghz=fmax,
                    iddq_ma=round(1.2 + random.uniform(0.1, 0.5), 3),
                    temp_c=25.0,
                    extended_params={
                        "row": row,
                        "column": col,
                        "bin": res,
                    },
                    tested_at=_utcnow(),
                )
            )
    return dies


async def seed_database_if_empty(session: AsyncSession) -> bool:
    """Checks if the database is already seeded; if not, inserts initial test floor data."""
    existing_site = await session.scalar(select(Site).limit(1))
    if existing_site:
        return False  # Already seeded

    now = _utcnow()

    # 1. Sites & Testers
    site = Site(
        site_id="SITE-01",
        name="Fab-1 Alpha Production",
        location="Bangalore Silicon Campus",
        timezone="Asia/Kolkata",
        created_at=now,
    )
    session.add(site)

    testers = [
        Tester(
            tester_id="ADV-93K-01",
            site_id="SITE-01",
            model="Advantest V93000 SmarTest 8",
            head_count=2,
            status="ACTIVE",
            installed_at=now.date(),
        ),
        Tester(
            tester_id="ADV-93K-02",
            site_id="SITE-01",
            model="Advantest V93000 SmarTest 8",
            head_count=2,
            status="ACTIVE",
            installed_at=now.date(),
        ),
    ]
    session.add_all(testers)

    # 2. Lots & Wafers
    lot = Lot(
        lot_id="LOT-2026-A1",
        site_id="SITE-01",
        product_code="VL-AI-SOC-5NM",
        process_node="5nm",
        status="IN_TEST",
        target_yield_pct=95.0,
        started_at=now - datetime.timedelta(days=2),
    )
    session.add(lot)

    wafer = Wafer(
        wafer_id="WFR-9082",
        lot_id="LOT-2026-A1",
        site_id="SITE-01",
        wafer_number=12,
        diameter_mm=300,
        status="COMPLETED",
        caption="Lot 2026-A1 - Wafer 12 (300mm Silicon)",
        total_dies=180,
        tested_dies=180,
        pass_dies=169,
        fail_dies=4,
        retest_dies=6,
        reclass_dies=1,
        fpy_pct=93.9,
        final_yield_pct=94.2,
        bin_summary={"pass": 169, "retest": 6, "fail": 4, "reclass": 1},
        started_at=now - datetime.timedelta(hours=6),
        completed_at=now,
        updated_at=now,
    )
    session.add(wafer)
    await session.flush()

    # Dies
    dies = generate_die_grid("WFR-9082", "LOT-2026-A1", "SITE-01", total_dies=225)
    # Align counts with wafer summary
    pass_n = sum(1 for d in dies if d.result == "pass")
    fail_n = sum(1 for d in dies if d.result == "fail")
    retest_n = sum(1 for d in dies if d.result == "retest")
    reclass_n = sum(1 for d in dies if d.result == "reclass")
    wafer.total_dies = len(dies)
    wafer.tested_dies = len(dies)
    wafer.pass_dies = pass_n
    wafer.fail_dies = fail_n
    wafer.retest_dies = retest_n
    wafer.reclass_dies = reclass_n
    wafer.final_yield_pct = round((pass_n / len(dies)) * 100.0, 1) if dies else 94.2
    wafer.bin_summary = {
        "pass": pass_n,
        "retest": retest_n,
        "fail": fail_n,
        "reclass": reclass_n,
    }
    session.add_all(dies)

    # 3. KPI Definitions & Measurements
    kpi_raw = [
        ("retest_reduction", "Retest Reduction", "%", 0, 25, 22.4, 19.1, "up", "on_track",
         [8.0, 12.0, 15.0, 18.0, 20.0, 21.5, 22.4], "retest_ai", "Second-pass retest recovery recommendations"),
        ("m_bist_shmoo", "SHMOO ML-Based Optimization", "%", 90, 98, 96.4, 94.8, "up", "on_track",
         [90.0, 91.5, 93.0, 94.2, 95.1, 95.8, 96.4], "shmoo_ml", "Shmoo topology classification and boundary extraction"),
        ("test_time_reduction", "Test Time Optimization", "%", 100, 80, 18.5, 16.2, "up", "on_track",
         [100.0, 94.0, 90.0, 86.0, 84.0, 82.5, 81.5], "test_time", "Vector pattern selection test cycle speedup"),
        ("false_failure_reduction", "False Failure Reduction", "%", 0, 50, 42.1, 38.0, "up", "on_track",
         [10.0, 18.0, 25.0, 30.0, 36.0, 40.0, 42.1], "dtl", "Dynamic guardband Cpk tuning"),
        ("yield_improvement", "Yield Improvement", "%", 91.2, 95.0, 3.8, 3.2, "up", "on_track",
         [91.2, 92.0, 92.5, 93.1, 93.8, 94.2, 95.0], "yield_advisor", "AI adaptive limit optimization yield gain"),
        ("escape_prevention", "Escape Prevention", "%", 97.0, 99.5, 99.1, 98.6, "up", "on_track",
         [97.0, 97.4, 97.9, 98.3, 98.6, 98.9, 99.1], "dtl", "Marginal-die escape screening"),
        ("pattern_count_reduction", "Pattern Count Reduction", "%", 0, 40, 31.0, 27.5, "up", "on_track",
         [10.0, 16.0, 21.0, 24.0, 27.0, 29.0, 31.0], "test_time", "Vector-memory pattern compression"),
        ("shmoo_yield_analysis", "Shmoo Yield Analysis", "%", 90, 98, 96.4, 95.1, "up", "on_track",
         [90.0, 92.0, 94.0, 95.0, 95.5, 96.0, 96.4], "shmoo_ml", "Comprehensive Shmoo Yield tracking"),
        ("shmoo_debugging", "Shmoo Debugging", "", 0, 0, 3.0, 4.0, "down", "on_track",
         [6.0, 5.0, 5.0, 4.0, 4.0, 3.0, 3.0], "shmoo_ml", "Active debug incidents"),
        ("shmoo_binning", "Shmoo Binning", "", 6, 10, 8.0, 7.0, "up", "on_track",
         [6.0, 6.0, 7.0, 7.0, 7.0, 8.0, 8.0], "shmoo_ml", "Active frequency bins"),
        ("shmoo_characterization", "Shmoo Characterization", "%", 88, 95, 92.5, 91.0, "up", "on_track",
         [88.0, 89.0, 90.0, 91.0, 91.5, 92.0, 92.5], "shmoo_ml", "Characterization coverage"),
        ("vector_memory_optimization", "Vector Memory", "%", 0, 30, 24.0, 21.2, "up", "on_track",
         [12.0, 15.0, 18.0, 20.0, 22.0, 23.0, 24.0], "test_time", "Vector memory RAM savings"),
    ]

    for k_id, name, unit, base, tgt, val, prev, trend, status, spk, agent, desc in kpi_raw:
        kdef = KPIDefinition(
            kpi_id=k_id,
            name=name,
            unit=unit,
            baseline_value=float(base),
            target_value=float(tgt),
            higher_is_better=(trend != "down"),
            owner_agent=agent,
            description=desc,
        )
        meas = KPIMeasurement(
            kpi_id=k_id,
            site_id="SITE-01",
            lot_id="LOT-2026-A1",
            tester_id="ADV-93K-01",
            value=float(val),
            previous_value=float(prev),
            improvement_pct=round(float(val - prev), 2),
            trend=trend,
            status=status,
            spark=spk,
            recorded_at=now,
        )
        kdef.measurements.append(meas)
        session.add(kdef)

    await session.flush()

    # 4. Dynamic Test Limits
    limits = [
        DTLRecommendation(
            limit_id="LIM-VDD-01",
            site_id="SITE-01",
            tester_id="ADV-93K-01",
            lot_id="LOT-2026-A1",
            parameter="VDD_MIN_V",
            test_name="Low-VDD Functional Speedpath",
            name="VDD Core Minimum Voltage",
            previous_limit=0.75,
            current_limit=0.72,
            delta=-0.03,
            change_pct=-4.0,
            direction="tightened",
            cpk_current=1.67,
            cpk_target=1.50,
            confidence=0.98,
            reason="Process capability Cpk = 1.67 exceeds target 1.50. Tightened limit to prevent marginal timing escapes.",
            status="RECOMMENDED",
            created_at=now,
            updated_at=now,
        ),
        DTLRecommendation(
            limit_id="LIM-FREQ-02",
            site_id="SITE-01",
            tester_id="ADV-93K-02",
            lot_id="LOT-2026-A1",
            parameter="FMAX_GHZ",
            test_name="MBIST Fmax Characterization",
            name="Maximum Memory Frequency",
            previous_limit=2.10,
            current_limit=2.25,
            delta=0.15,
            change_pct=7.1,
            direction="widened",
            cpk_current=1.82,
            cpk_target=1.50,
            confidence=0.95,
            reason="Operating margin boundary supports higher frequency binning with 99.2% confidence.",
            status="ACTIVE",
            created_at=now,
            updated_at=now,
        ),
    ]
    session.add_all(limits)

    # 5. Test Floor Events
    events = [
        TestFloorEvent(
            event_id="EVT-1001",
            sequence_number=1,
            site_id="SITE-01",
            tester_id="ADV-93K-01",
            lot_id="LOT-2026-A1",
            wafer_id="WFR-9082",
            severity="INFO",
            event_type="dynamic_limit_updated",
            source_agent="dtl_agent",
            message="Dynamic limit LIM-VDD-01 recommended tightening based on 3-month Cpk trend.",
            metadata_json={},
            acknowledged=False,
            created_at=now - datetime.timedelta(minutes=45),
        ),
        TestFloorEvent(
            event_id="EVT-1002",
            sequence_number=2,
            site_id="SITE-01",
            tester_id="ADV-93K-02",
            lot_id="LOT-2026-A1",
            wafer_id="WFR-9082",
            severity="PASS",
            event_type="optimization_completed",
            source_agent="shmoo_ml",
            message="Shmoo ML classifier verified Normal Pass region for Wafer WFR-9082.",
            metadata_json={},
            acknowledged=False,
            created_at=now - datetime.timedelta(minutes=30),
        ),
        TestFloorEvent(
            event_id="EVT-1003",
            sequence_number=3,
            site_id="SITE-01",
            tester_id="ADV-93K-01",
            lot_id="LOT-2026-A1",
            wafer_id="WFR-9082",
            die_id="DIE-07-08",
            severity="WARN",
            event_type="escape_risk_detected",
            source_agent="retest_ai",
            message="Marginal timing die flagged on SITE-01 — escape screen applied.",
            metadata_json={},
            acknowledged=False,
            created_at=now - datetime.timedelta(minutes=15),
        ),
        TestFloorEvent(
            event_id="EVT-1004",
            sequence_number=4,
            site_id="SITE-01",
            tester_id="ADV-93K-01",
            lot_id="LOT-2026-A1",
            wafer_id="WFR-9082",
            severity="INFO",
            event_type="wafer_progress",
            source_agent="ate_orchestrator",
            message="Wafer WFR-9082 180/180 dies tested. Yield 94.2%.",
            metadata_json={},
            acknowledged=False,
            created_at=now - datetime.timedelta(minutes=5),
        ),
    ]
    session.add_all(events)

    # 6. Equipment Maintenance Asset & History
    asset = EquipmentAsset(
        asset_id="AST-ADV-93K-01",
        tester_id="ADV-93K-01",
        site_id="SITE-01",
        name="Advantest V93000 Tester #1 Pin Electronics",
        component_type="PE_CARD_3",
        health_pct=92.5,
        status="HEALTHY",
        rul_days=145,
        failure_probability=0.04,
        confidence=0.96,
        severity="LOW",
        recommended_action="Routine calibration at next planned maintenance cycle.",
        updated_at=now,
    )
    session.add(asset)

    # Historical series (15 days)
    history_records: List[EquipmentHealthHistory] = []
    for i in range(14, -1, -1):
        rec_date = (now - datetime.timedelta(days=i)).date()
        health = round(max(80.0, 92.5 - i * 0.4), 1)
        prob = round(min(0.2, 0.04 + i * 0.002), 3)
        history_records.append(
            EquipmentHealthHistory(
                asset_id="AST-ADV-93K-01",
                recorded_date=rec_date,
                health_pct=health,
                failure_probability=prob,
            )
        )
    session.add_all(history_records)

    # 7. Default Users
    users = [
        User(
            user_id="USR-LOCAL-01",
            username="viewer",
            email="viewer@verilumen.internal",
            role="VIEWER",
            full_name="ATE Guest Viewer",
            default_site_id="SITE-01",
            is_active=True,
            created_at=now,
        ),
        User(
            user_id="USR-LOCAL-02",
            username="test_eng",
            email="engineer@verilumen.internal",
            role="TEST_ENGINEER",
            full_name="Senior Test Engineer",
            default_site_id="SITE-01",
            is_active=True,
            created_at=now,
        ),
        User(
            user_id="USR-LOCAL-03",
            username="admin",
            email="admin@verilumen.internal",
            role="ADMIN",
            full_name="Verilumen System Admin",
            default_site_id="SITE-01",
            is_active=True,
            created_at=now,
        ),
    ]
    session.add_all(users)

    await session.commit()
    return True
