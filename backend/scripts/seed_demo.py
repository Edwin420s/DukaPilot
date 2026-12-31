from app.core.database import Base, SessionLocal, engine
from app.models import entities  # noqa: F401
from app.services.demo_seed import ensure_demo_data


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        res = ensure_demo_data(db)
        print("DukaPilot demo seed status:", res)
    finally:
        db.close()


if __name__ == "__main__":
    main()
