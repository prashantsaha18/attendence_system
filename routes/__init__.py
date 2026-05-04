from .auth import auth_bp
from .employees import employees_bp
from .recognition import recognize_bp
from .attendance import attendance_bp
from .me import me_bp

__all__ = ["auth_bp", "employees_bp", "recognize_bp", "attendance_bp", "me_bp"]
