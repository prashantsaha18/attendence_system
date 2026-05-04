import logging
from datetime import datetime, date, timedelta
from typing import Optional

from models.database import db, AttendanceRecord, Employee, RecognitionLog

logger = logging.getLogger(__name__)


class AttendanceService:

    @staticmethod
    def check_in(employee: Employee, confidence: float, ip: str = None) -> AttendanceRecord:
        today = date.today()
        now   = datetime.utcnow()

        existing = AttendanceRecord.query.filter_by(employee_id=employee.id, date=today).first()

        # second scan of the day = check-out
        if existing and existing.check_in:
            return AttendanceService.check_out(employee, confidence, ip)

        status = AttendanceService._get_status(now)
        record = existing or AttendanceRecord(employee_id=employee.id, date=today)
        record.check_in   = now
        record.status     = status
        record.confidence = confidence
        record.ip_address = ip

        db.session.add(record)
        db.session.commit()
        logger.info("check-in: %s at %s (%s)", employee.name, now, status)
        return record

    @staticmethod
    def check_out(employee: Employee, confidence: float, ip: str = None) -> AttendanceRecord:
        today = date.today()
        now   = datetime.utcnow()

        record = AttendanceRecord.query.filter_by(employee_id=employee.id, date=today).first()

        if not record or not record.check_in:
            record = AttendanceRecord(
                employee_id=employee.id, date=today,
                check_in=now, status="present",
                confidence=confidence, ip_address=ip,
            )
            db.session.add(record)

        record.check_out  = now
        record.confidence = confidence

        if record.check_in:
            hours = (now - record.check_in).total_seconds() / 3600
            if hours < 4:
                record.status = "half_day"

        db.session.commit()
        logger.info("check-out: %s at %s", employee.name, now)
        return record

    @staticmethod
    def _get_status(check_in_time: datetime) -> str:
        from config import Config
        cutoff = check_in_time.replace(
            hour=Config.WORK_START_HOUR,
            minute=Config.LATE_THRESHOLD_MINUTES,
            second=0, microsecond=0,
        )
        return "late" if check_in_time > cutoff else "present"

    @staticmethod
    def get_today_records():
        return (
            AttendanceRecord.query
            .filter_by(date=date.today())
            .join(Employee)
            .order_by(AttendanceRecord.check_in.desc())
            .all()
        )

    @staticmethod
    def get_records_range(start: date, end: date, department: str = None):
        q = AttendanceRecord.query.join(Employee).filter(
            AttendanceRecord.date.between(start, end)
        )
        if department:
            q = q.filter(Employee.department == department)
        return q.order_by(AttendanceRecord.date.desc()).all()

    @staticmethod
    def get_employee_records(employee_id: int, days: int = 30):
        since = date.today() - timedelta(days=days)
        return (
            AttendanceRecord.query
            .filter(
                AttendanceRecord.employee_id == employee_id,
                AttendanceRecord.date >= since,
            )
            .order_by(AttendanceRecord.date.desc())
            .all()
        )

    @staticmethod
    def daily_summary(target_date: date = None) -> dict:
        target_date = target_date or date.today()
        total   = Employee.query.filter_by(is_active=True).count()
        records = AttendanceRecord.query.filter_by(date=target_date).all()
        present = sum(1 for r in records if r.status in ("present", "late"))
        late    = sum(1 for r in records if r.status == "late")

        return {
            "date":            target_date.isoformat(),
            "total_employees": total,
            "present":         present,
            "absent":          max(total - len(records), 0),
            "late":            late,
            "half_day":        sum(1 for r in records if r.status == "half_day"),
            "on_leave":        sum(1 for r in records if r.status == "on_leave"),
            "attendance_rate": round((present / total * 100) if total else 0, 1),
        }

    @staticmethod
    def log_recognition(employee: Optional[Employee], recognized: bool,
                        confidence: float, action: str, ip: str = None):
        log = RecognitionLog(
            employee_id=employee.id if employee else None,
            recognized=recognized,
            confidence=confidence,
            action=action,
            ip_address=ip,
        )
        db.session.add(log)
        db.session.commit()

    @staticmethod
    def recent_logs(limit: int = 50):
        return (
            RecognitionLog.query
            .order_by(RecognitionLog.timestamp.desc())
            .limit(limit)
            .all()
        )


attendance_service = AttendanceService()
