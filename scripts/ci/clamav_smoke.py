"""Exercise the real clamd transport against synthetic, harmless input."""

import os
import socket
import time
from io import BytesIO

from fastapi import HTTPException
from pypdf import PdfWriter

from app.documents import scan, validate


def main():
    port = int(os.environ["CLAMD_LOCAL_PORT"])
    for _ in range(120):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1) as connection:
                connection.sendall(b"zPING\0")
                response = bytearray()
                while len(response) < 5:
                    chunk = connection.recv(5 - len(response))
                    if not chunk:
                        break
                    response.extend(chunk)
                if response == b"PONG\0":
                    break
        except OSError:
            pass
        time.sleep(1)
    else:
        raise SystemExit("ClamAV did not become ready.")

    buffer = BytesIO()
    pdf = PdfWriter()
    pdf.add_blank_page(width=72, height=72)
    pdf.write(buffer)
    validate(buffer.getvalue(), "application/pdf")
    scan(buffer.getvalue())

    # The official harmless EICAR test file, split to avoid storing a detected file.
    eicar = b"X5O!P%@AP[4" + bytes([92]) + b"PZX54(P^)7CC)7}" + b"$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
    try:
        scan(eicar)
    except HTTPException as rejected:
        if rejected.status_code != 422:
            raise SystemExit("ClamAV did not return a detection verdict.") from None
    else:
        raise SystemExit("ClamAV failed to reject the harmless EICAR fixture.")
    print("ClamAV accepted the synthetic PDF and rejected the harmless EICAR fixture.")


if __name__ == "__main__":
    main()
