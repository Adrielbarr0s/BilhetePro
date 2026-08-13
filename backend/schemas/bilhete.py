from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
from .bilhete import StatusEnum

class JogoSchema(BaseModel):
    time_casa: str
    time_fora: str
    mercado: str
    odd: float
    probabilidade: float # Calculated by stats service (e.g., 75.5)

class BilheteBase(BaseModel):
    jogos: List[JogoSchema]
    valor_apostado: float

class BilheteCreate(BilheteBase):
    pass

class BilheteUpdate(BaseModel):
    status: StatusEnum

class BilheteResponse(BilheteBase):
    id: int
    odd_total: float
    retorno_potencial: float
    status: StatusEnum
    created_at: datetime

    class Config:
        from_attributes = True

class DashboardStats(BaseModel):
    saldo_atual: float
    roi_percentage: float
    taxa_acerto: float
    bilhetes_green: int
    bilhetes_red: int
