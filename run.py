import os
from app import create_app
app = create_app("development")
if __name__ == "__main__":
    print("\n  Attendance System — http://localhost:5000\n")
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=True)
