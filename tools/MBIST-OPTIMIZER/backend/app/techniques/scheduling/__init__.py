def build_schedule(scenario_id: str = "configured", algorithm: str = "memory_id_first_fit"):
    """Run one baseline under a named scenario.

    The shipped constraint file is not modified. An unset power cap is reported as
    not power-validated. This does not invent a silicon power limit.
    """
    from app.core.config import settings
    from app.techniques.scheduling.engine import ScheduleEngine

    return ScheduleEngine(settings).run_baseline(scenario_id, algorithm).metrics
