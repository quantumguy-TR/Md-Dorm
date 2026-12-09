"""Yükleme sınırı deneyi. Veritabanı yoktur."""

import os

from fastapi import FastAPI, File, UploadFile

from mdorm.upload_limit import UploadLimitMiddleware

app = FastAPI()
app.add_middleware(UploadLimitMiddleware)


@app.post("/v1/sozlesmeler/x/belgeler")
async def take(dosya: UploadFile = File(...)):
    data = await dosya.read()
    sink = os.environ.get("MDORM_UPLOAD_SINK")
    if sink:
        with open(sink, "wb") as handle:
            handle.write(data)
    return {"n": len(data)}
