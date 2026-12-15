from Constantes import *
from Configuration import NUMERO_DE_SECCOES
from math import pi
import numpy as np

Lift = FATOR_DE_CARGA*PESO
Coeficiente_Sustentacao = 2*Lift/(DENSIDADE*VELOCIDADE_DO_AVIAO**2*AREA_ALAR)
Alpha_Graus = Coeficiente_Sustentacao*(ENVERGADURA+2*CORDA_MEDIA)/(0.011*ENVERGADURA*pi**2) - 4
Alpha = np.deg2rad(Alpha_Graus)

#Cargas de inercia
Forca_1 = MASSA_INERCIA_1*ACELERACAO_GRAVITICA*FATOR_DE_CARGA * np.cos(Alpha)
Forca_2 = MASSA_INERCIA_2*ACELERACAO_GRAVITICA*FATOR_DE_CARGA * np.cos(Alpha)
Forca_3 = MASSA_INERCIA_3*ACELERACAO_GRAVITICA*FATOR_DE_CARGA * np.cos(Alpha)

MOMENTO_EMPENAGEM_HORIZONTAL = 0.5*DENSIDADE*VELOCIDADE_DO_AVIAO**2*AREA_ALAR*CORDA_MEDIA*COEFICIENTE_DE_MOMENTO
FORCA_BALANCEAMENTO = (MOMENTO_EMPENAGEM_HORIZONTAL-FATOR_DE_CARGA*PESO*CENTRO_GRAVIDADE)/(COMPRIMENTO_FUSELAGEM-CENTRO_AERODINAMICO)
CARGA_EMPENAGEM_HORIZONTAL = FORCA_BALANCEAMENTO * np.cos(Alpha)
FORCA_HORIZONTAL = FORCA_BALANCEAMENTO/2

Delta_Z = COMPRIMENTO_FUSELAGEM/(NUMERO_DE_SECCOES-1)

#Forcas em X
ForcaX_Constante = FORCA_HORIZONTAL

Usar_Massa_Fuselagem = True
def Obter_Forcas_e_Momentos(Z, Peso_Por_Metro):
    """Vetorizado. Z: posicoes das seccoes ordenadas da cauda (COMPRIMENTO_FUSELAGEM) ate 0.
    Peso_Por_Metro: peso por metro de cada seccao (integrado exatamente para variacao linear por troco)."""
    Z = np.asarray(Z, dtype=float)
    #Edge Case
    if np.any((Z < 0) | (Z > COMPRIMENTO_FUSELAGEM)):
        raise ValueError(f"Lamento. Ha seccoes fora dos limites da fuselagem: {Z[(Z < 0) | (Z > COMPRIMENTO_FUSELAGEM)]}")

    #Peso da cauda atras de cada seccao e o seu momento em relacao a seccao (exato para peso por metro linear em z)
    Peso_PM = np.asarray(Peso_Por_Metro, dtype=float)
    if Z.ndim == 0 or len(Z) <= 1:
        Peso_Cauda_Total, Momento_Peso_Cauda = 0.0*Z, 0.0*Z
    else:
        dz = np.abs(np.diff(Z))
        w_a, w_b = Peso_PM[1:], Peso_PM[:-1]
        Peso_Seg = np.concatenate(([0.0], 0.5*(w_a + w_b)*dz))
        Momento_Origem_Seg = np.concatenate(([0.0], Z[1:]*0.5*(w_a + w_b)*dz + (w_a/6 + w_b/3)*dz**2))
        Fator = FATOR_DE_CARGA*np.cos(Alpha)
        Peso_Cauda_Total = np.cumsum(Peso_Seg)*Fator
        Momento_Peso_Cauda = (np.cumsum(Momento_Origem_Seg) - Z*np.cumsum(Peso_Seg))*Fator
    if not Usar_Massa_Fuselagem:
        Peso_Cauda_Total, Momento_Peso_Cauda = 0*Z, 0*Z

    #Momentos em Y
    MomentoY = FORCA_HORIZONTAL*(COMPRIMENTO_FUSELAGEM - Z)

    #Forcas em Y
    Troco = [(0 <= Z) & (Z < POSICAO_INERCIA_1), (POSICAO_INERCIA_1 <= Z) & (Z < POSICAO_INERCIA_2), (POSICAO_INERCIA_2 <= Z) & (Z <= COMPRIMENTO_FUSELAGEM)]
    ForcaY = np.select(Troco, [
        CARGA_EMPENAGEM_HORIZONTAL-Forca_3-Forca_2-Forca_1,
        CARGA_EMPENAGEM_HORIZONTAL-Forca_3-Forca_2,
        CARGA_EMPENAGEM_HORIZONTAL-Forca_3]) - Peso_Cauda_Total
        
    ForcaZ = ForcaY*np.tan(Alpha) #sin/cos = tan
    ForcaX = np.full_like(Z, ForcaX_Constante)
    
    #Momentos em X
    MomentoX = np.select(Troco, [
        (CARGA_EMPENAGEM_HORIZONTAL-Forca_3)*(COMPRIMENTO_FUSELAGEM-POSICAO_INERCIA_2)+(CARGA_EMPENAGEM_HORIZONTAL-Forca_3-Forca_2)*(POSICAO_INERCIA_2-POSICAO_INERCIA_1)+(CARGA_EMPENAGEM_HORIZONTAL-Forca_3-Forca_2-Forca_1)*(POSICAO_INERCIA_1-Z),
        (CARGA_EMPENAGEM_HORIZONTAL-Forca_3)*(COMPRIMENTO_FUSELAGEM-POSICAO_INERCIA_2)+(CARGA_EMPENAGEM_HORIZONTAL-Forca_3-Forca_2)*(POSICAO_INERCIA_2-Z),
        (CARGA_EMPENAGEM_HORIZONTAL-Forca_3)*(COMPRIMENTO_FUSELAGEM-Z)]) - Momento_Peso_Cauda

    return (ForcaX,ForcaY,ForcaZ),(-MomentoX,-MomentoY)
