import argparse
import time

from waitress import serve

from . import create_app, db


def main():
    parser = argparse.ArgumentParser(description="RelevoLab · servidor del MVP")
    parser.add_argument("--demo", action="store_true", help="Cargar datos y cuentas de demostración.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    app = create_app({"DEMO": args.demo})
    if args.demo:
        with app.app_context():
            db.seed(db.connection(), int(time.time()))
    print(f"RelevoLab está disponible en http://127.0.0.1:{args.port}", flush=True)
    serve(app, host="127.0.0.1", port=args.port, threads=4)


if __name__ == "__main__":
    main()
