from fastapi import FastAPI

app = FastAPI(title="Nusantara CRM Assistant")

@app.get("/health")
def health():
    return {"status": "ok"}
