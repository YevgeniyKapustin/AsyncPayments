from fastapi import FastAPI

from src.bootstrap.app import FastAPIApplicationBuilder

app: FastAPI = FastAPIApplicationBuilder().build()
