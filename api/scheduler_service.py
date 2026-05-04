from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

import db


class WeeklyScheduleService:
    def __init__(self, run_manager):
        self._run_manager = run_manager
        self._scheduler = BackgroundScheduler()

    def start(self) -> None:
        if not self._scheduler.running:
            self._scheduler.start()
        self.reload_from_db()

    def shutdown(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)

    def reload_from_db(self) -> None:
        for job in self._scheduler.get_jobs():
            self._scheduler.remove_job(job.id)

        schedules = db.list_schedules()
        for schedule in schedules:
            if not bool(schedule["enabled"]):
                continue
            self._register(schedule)

    def _register(self, schedule: dict) -> None:
        hh, mm = schedule["run_time_local"].split(":")
        trigger = CronTrigger(
            day_of_week=schedule["day_of_week"],
            hour=int(hh),
            minute=int(mm),
        )
        self._scheduler.add_job(
            self._trigger_run,
            trigger=trigger,
            id=schedule["schedule_id"],
            replace_existing=True,
            kwargs={"schedule_id": schedule["schedule_id"]},
        )

    def _trigger_run(self, schedule_id: str) -> None:
        schedule = db.get_schedule(schedule_id)
        if not schedule:
            return
        if not bool(schedule["enabled"]):
            return

        self._run_manager.create_run(
            report_type=schedule["report_type"],
            params=schedule["params"],
            output_base_path=schedule["output_base_path"],
            schedule_id=schedule_id,
        )
