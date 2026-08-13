from sqlalchemy import Column, Integer, String, Float, DateTime, Enum, JSON
from sqlalchemy.sql import func
from ..database import Base
import enum

class StatusEnum(str, enum.Enum):
    PENDENTE = "PENDENTE"
    GREEN = "GREEN"
    RED = "RED"

class Bilhete(Base):
    __tablename__ = "bilhetes"

    id = Column(Integer, primary_key=True, index=True)
    jogos = Column(JSON, nullable=False) # Store the list of games
    odd_total = Column(Float, nullable=False)
    valor_apostado = Column(Float, nullable=False)
    retorno_potencial = Column(Float, nullable=False)
    status = Column(Enum(StatusEnum), default=StatusEnum.PENDENTE)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
