from Constantes import *
from Materiais import Materials_List
from math import pi
import numpy as np

NUMERO_DE_SECCOES = 100

#Definir uma array com as dimensoes H e W entre 0 a COMPRIMENTO DA FUSELAGEM com tamanho de NUMERO_DE_SECCOES
h_altura = [0.9*(1-0.5*Z/COMPRIMENTO_FUSELAGEM) for Z in np.linspace(0, COMPRIMENTO_FUSELAGEM, NUMERO_DE_SECCOES)]
w_diametro = [1.5*(1-0.7*Z/COMPRIMENTO_FUSELAGEM) for Z in np.linspace(0, COMPRIMENTO_FUSELAGEM, NUMERO_DE_SECCOES)]

#PASSO DE Z, distancia entre cada seccao.
Passo_Z = COMPRIMENTO_FUSELAGEM/NUMERO_DE_SECCOES

Rho_Vector = np.array([Material.rho for Material in Materials_List], dtype=float)
Custo_Vector = np.array([Material.Cost * Material.rho for Material in Materials_List], dtype=float)

rho_Hs, rho_Hf, rho_G = Rho_Vector
Custo_Hs, Custo_Hf, Custo_G = [Material.Cost for Material in Materials_List]

W_Diametro_Sum = sum(w_diametro)
H_Altura_Sum = sum(h_altura)

K1 = 2*ESPESSURA_CAMADA*Passo_Z*H_Altura_Sum + ESPESSURA_CAMADA*Passo_Z*pi*0.5*W_Diametro_Sum
K2 = ESPESSURA_CAMADA*Passo_Z*W_Diametro_Sum
K3 = 4*ESPESSURA_CAMADA*COMPRIMENTO_FUSELAGEM

Rho = Rho_Vector


def _Massa_e_Custo_Vetorizada(Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K, Espessura):
    """Massa e custo exatos para arrays (..., 3) de camadas por material. As somas sobre as seccoes
    sao polinomios em T1 e T2, logo calculam-se com as somas de h_altura e w_diametro."""
    Lam1, Lam2, Lam3 = (np.asarray(Lam, dtype=float) for Lam in (Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K))
    N1, N2, N3 = Lam1.sum(-1), Lam2.sum(-1), Lam3.sum(-1)
    T1, T2, T3 = N1*ESPESSURA_CAMADA, N2*ESPESSURA_CAMADA, N3*ESPESSURA_CAMADA
    N_Seccoes = len(h_altura)
    V_Barras_Vertical  = Passo_Z*2*(H_Altura_Sum*T1 - N_Seccoes*T2*T1/2)
    V_Semicirculo      = Passo_Z*pi/2*(W_Diametro_Sum*T1 - N_Seccoes*T1**2)
    V_Barra_Horizontal = Passo_Z*(W_Diametro_Sum*T2 - 2*N_Seccoes*T1*T2)
    V_Tensores         = COMPRIMENTO_FUSELAGEM*4*T3*Espessura
    with np.errstate(invalid="ignore", divide="ignore"):
        #(rho medio)*Volume = (soma camadas*rho / N)*Volume; com N = 0 o volume tambem e 0
        Por_Camada = lambda Lam, N, Vetor: np.where(N > 0, (Lam @ Vetor)/np.where(N > 0, N, 1), 0.0)
        M_Total = Por_Camada(Lam1, N1, Rho_Vector)*(V_Barras_Vertical + V_Semicirculo) + Por_Camada(Lam2, N2, Rho_Vector)*V_Barra_Horizontal + Por_Camada(Lam3, N3, Rho_Vector)*V_Tensores
        C_Total = Por_Camada(Lam1, N1, Custo_Vector)*(V_Barras_Vertical + V_Semicirculo) + Por_Camada(Lam2, N2, Custo_Vector)*V_Barra_Horizontal + Por_Camada(Lam3, N3, Custo_Vector)*V_Tensores
    return M_Total, C_Total


def Recalcular_Funcao_Minimo(Laminado1, Laminado2, Laminado3, Espessura):
    #Pegar nos laminados e somar todas as camadas com os mesmos materiais
    Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K = np.sum(Laminado1, axis=-2), np.sum(Laminado2, axis=-2), np.sum(Laminado3, axis=-2)
    return Funcao_Minimo_Por_Material(Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K, Espessura)


def Funcao_Minimo_Por_Material(Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K, Espessura):
    #Laminado*_Lista_K: numero de camadas de cada material (C_HS, C_HM, G), independentemente do angulo
    return float(Funcao_Minimo_Vetorizada(Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K, Espessura))


def Precalcular_Funcao_Minimo(Laminado1, Laminado2, Laminado3):
    Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K = np.sum(Laminado1, axis=-2), np.sum(Laminado2, axis=-2), np.sum(Laminado3, axis=-2)
    
    Massa_laminado1, Massa_laminado2, Massa_laminado3 = np.inner(Laminado1_Lista_K, Rho), np.inner(Laminado2_Lista_K, Rho), np.inner(Laminado3_Lista_K, Rho)
    Custo_laminado1, Custo_laminado2, Custo_laminado3 = np.inner(Laminado1_Lista_K, Custo_Vector), np.inner(Laminado2_Lista_K, Custo_Vector), np.inner(Laminado3_Lista_K, Custo_Vector)
    
    return Massa_laminado1, Massa_laminado2, Massa_laminado3, Custo_laminado1, Custo_laminado2, Custo_laminado3


def Funcao_Minimizante(Massa_laminado1, Massa_laminado2, Massa_laminado3, Custo_laminado1, Custo_laminado2, Custo_laminado3, Espessura):
    M_Total = Massa_laminado1*K1 + Massa_laminado2*K2 + Massa_laminado3*Espessura*K3
    C_Total = Custo_laminado1*K1 + Custo_laminado2*K2 + Custo_laminado3*Espessura*K3
    
    return M_Total*0.6 + 0.004*C_Total


def Massa(Laminado1, Laminado2, Laminado3, Espessura):
    Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K = np.sum(Laminado1, axis=-2), np.sum(Laminado2, axis=-2), np.sum(Laminado3, axis=-2)
    M_Total, _ = _Massa_e_Custo_Vetorizada(Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K, Espessura)
    return float(M_Total) if np.ndim(M_Total) == 0 else M_Total


def Custo(Laminado1, Laminado2, Laminado3, Espessura):
    Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K = np.sum(Laminado1, axis=-2), np.sum(Laminado2, axis=-2), np.sum(Laminado3, axis=-2)
    _, C_Total = _Massa_e_Custo_Vetorizada(Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K, Espessura)
    return float(C_Total) if np.ndim(C_Total) == 0 else C_Total


def Funcao_Minimo_Organizado(Massa_laminado1, Massa_laminado2, Massa_laminado3, Custo_laminado1, Custo_laminado2, Custo_laminado3, Espessura, Lam_1, Lam_3, Min):
    M_Total = Massa_laminado1[Lam_1]*K1 + Massa_laminado2*K2 + Massa_laminado3[Lam_3]*Espessura*K3
    C_Total = Custo_laminado1[Lam_1]*K1 + Custo_laminado2*K2 + Custo_laminado3[Lam_3]*Espessura*K3
    F_Min = M_Total*0.6 + 0.004*C_Total
    
    Range = np.argsort(F_Min[F_Min < Min])
    
    return Range


def Funcao_Minimo_Vetorizada(Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K, Espessura):
    """Igual a Funcao_Minimo_Por_Material, para arrays (..., 3) de camadas por material."""
    M_Total, C_Total = _Massa_e_Custo_Vetorizada(Laminado1_Lista_K, Laminado2_Lista_K, Laminado3_Lista_K, Espessura)
    return M_Total*0.6 + 0.4*C_Total/100
