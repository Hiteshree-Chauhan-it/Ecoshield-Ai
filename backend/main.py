from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from contextlib import asynccontextmanager
from api.routes import router
from utils.logger import app_logger
 
 
@asynccontextmanager
async def lifespan(app: FastAPI):
    app_logger.info("Ecoshield AI — ESG Fraud Detection API starting…")
    yield
    app_logger.info("API shutting down.")
 
 
app = FastAPI(
    title="Ecoshield AI — ESG Fraud Detection",
    description="Detects greenwashing and ESG misreporting in corporate reports.",
    version="2.0.0",
    lifespan=lifespan,
)
 
# GZip large responses — reduces payload size by 60–80% for typical results
app.add_middleware(GZipMiddleware, minimum_size=1000)
 
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",   # Vite dev server
        "http://localhost:5173",   # Vite alternative port
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
 
app.include_router(router, prefix="/api/v1")
 
 
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        # These prevent timeouts on slow PDF processing
        timeout_keep_alive=300,
        workers=1,          # single worker — avoids multiprocessing issues with PyMuPDF
    )