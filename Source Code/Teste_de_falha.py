import math
import numpy as np

#Com numba os criterios sao compilados (muito mais rapido). Sem numba usa-se a versao numpy, com os mesmos resultados.
try:
    from numba import njit
    USAR_NUMBA = True
except ImportError:
    USAR_NUMBA = False

#Cada criterio da o indice de falha IF = 1/lambda, onde lambda e o fator de carga ate a falha:
#a camada falha quando as tensoes sao multiplicadas por lambda.
#Com Fator de Segurança, o ponto falha quando lambda <= FS, i.e. IF >= 1/FS.
#Como Tsai-Hill e Hoffman nao sao lineares na tensao, o F.S aplica-se a lambda e nao diretamente a f.
Criterios = ("Tensao_X", "Compressao_X", "Tensao_Y", "Compressao_Y", "Corte", "Tsai_Hill", "Hoffman")
N_Criterios = len(Criterios)

ELEMENTOS_POR_BLOCO = 2**15 #camadas*pontos por bloco, para os arrays temporarios caberem na cache

def Indices_De_Falha(Tensao_x, Tensao_y, Tensao_xy, Laminado):
    """Tensoes do laminado em n pontos -> array (N_Criterios, ...) com o indice de falha maximo entre camadas, por criterio."""
    Tensao_x, Tensao_y, Tensao_xy = np.broadcast_arrays(*(np.asarray(Tensao, dtype=float) for Tensao in (Tensao_x, Tensao_y, Tensao_xy)))
    Forma = Tensao_x.shape
    Tx, Ty, Txy = (np.ascontiguousarray(T.ravel(), dtype=float) for T in (Tensao_x, Tensao_y, Tensao_xy))
    if USAR_NUMBA:
        Indices = np.empty((N_Criterios, Tx.shape[0]))
        _Indices_De_Falha_Compilado(Tx, Ty, Txy, Laminado.Matrizes_Stress, Laminado.Coeficientes_Camadas, Indices)
    else:
        Indices = Indices_De_Falha_Numpy(Tx, Ty, Txy, Laminado)
    return Indices.reshape((N_Criterios,) + Forma)

def Indices_De_Falha_Numpy(Tensao_x, Tensao_y, Tensao_xy, Laminado):
    Tensao_x, Tensao_y, Tensao_xy = np.broadcast_arrays(*(np.asarray(Tensao, dtype=float) for Tensao in (Tensao_x, Tensao_y, Tensao_xy)))
    Forma = Tensao_x.shape
    Tx, Ty, Txy = (T.ravel() for T in (Tensao_x, Tensao_y, Tensao_xy))
    N_Pontos = Tx.shape[0]
    Bloco = max(ELEMENTOS_POR_BLOCO//len(Laminado.Matrizes_Stress), 1)
    if N_Pontos <= Bloco:
        Indices = Indices_De_Falha_Bloco(Tx, Ty, Txy, Laminado)
    else:
        Indices = np.empty((N_Criterios, N_Pontos))
        for Inicio in range(0, N_Pontos, Bloco):
            Fatia = slice(Inicio, Inicio + Bloco)
            Indices[:, Fatia] = Indices_De_Falha_Bloco(Tx[Fatia], Ty[Fatia], Txy[Fatia], Laminado)
    return Indices.reshape((N_Criterios,) + Forma)

def Indices_De_Falha_Bloco(Tensao_x, Tensao_y, Tensao_xy, Laminado):

    #Tensoes nos eixos de cada camada: (Camadas, n). Matrizes_Stress[:, i, j] tem forma (Camadas, 1)
    M = Laminado.Matrizes_Stress[..., None]
    Tensao_1, Tensao_2, Tensao_12 = (M[:, i, 0]*Tensao_x + M[:, i, 1]*Tensao_y + M[:, i, 2]*Tensao_xy for i in range(3))
    Xt, Xc, Yt, Yc, S = Laminado.Resistencias
    Tracao_1, Tracao_2 = np.maximum(Tensao_1, 0), np.maximum(Tensao_2, 0)

    # Critérios NÃO INTERATIVOS (lineares)
    IF_Tensao_X     = Tracao_1/Xt
    IF_Compressao_X = np.maximum(-Tensao_1, 0)/Xc   #maximum(-x, 0) e nao -minimum(x, 0): este da -0.0, e 1/-0.0 = -inf
    IF_Tensao_Y     = Tracao_2/Yt
    IF_Compressao_Y = np.maximum(-Tensao_2, 0)/Yc
    IF_Corte        = np.abs(Tensao_12)/S

    # Critérios INTERATIVOS
    # Tsai-Hill: f e quadratico na tensao, f(lambda*sigma) = lambda^2 f(sigma), logo IF = sqrt(f)
    # X = Xt ou Xc conforme o sinal de Tensao_1 (e Y conforme Tensao_2), e Tensao_1*Tensao_2/X^2 = Tensao_2*(Tracao_1/Xt^2 + Compressao_1/Xc^2)
    f = (IF_Tensao_X**2 + IF_Compressao_X**2 + IF_Tensao_Y**2 + IF_Compressao_Y**2 + IF_Corte**2
         - Tensao_2*(IF_Tensao_X/Xt - IF_Compressao_X/Xc))
    IF_Tsai_Hill = np.sqrt(np.maximum(f, 0))

    # Hoffman: f(lambda*sigma) = lambda*Linear + lambda^2*Quadratico, falha quando igual a 1
    F1 = 1/Xt - 1/Xc
    F2 = 1/Yt - 1/Yc
    F11 = 1/(Xt*Xc)
    F22 = 1/(Yt*Yc)
    F33 = 1/S**2
    F12 = -1/(2*Xt*Xc)
    Linear = F1*Tensao_1 + F2*Tensao_2
    Quadratico = F11*Tensao_1**2 + F22*Tensao_2**2 + F33*Tensao_12**2 + 2*F12*Tensao_1*Tensao_2
    IF_Hoffman = np.maximum((Linear + np.sqrt(Linear**2 + 4*Quadratico))/2, 0)

    #Maximo entre camadas
    return np.array([Indice.max(axis=0) for Indice in (IF_Tensao_X, IF_Compressao_X, IF_Tensao_Y, IF_Compressao_Y,
                                                       IF_Corte, IF_Tsai_Hill, IF_Hoffman)])


def Coeficientes_Camadas(Laminado):
    """Por camada: inversos das resistencias e coeficientes de Hoffman, (Camadas, 10). Calculado uma vez por laminado."""
    Xt, Xc, Yt, Yc, S = (np.ravel(R) for R in Laminado.Resistencias)
    return np.ascontiguousarray(np.stack([1/Xt, 1/Xc, 1/Yt, 1/Yc, 1/S,
                                          1/Xt - 1/Xc, 1/Yt - 1/Yc,   #F1, F2
                                          1/(Xt*Xc), 1/(Yt*Yc),       #F11, F22
                                          -1/(2*Xt*Xc)], axis=1))     #F12 (F33 = (1/S)^2)

def _Indices_De_Falha_Pontos(Tensao_x, Tensao_y, Tensao_xy, M, C, Indices):
    #Mesmas formulas que Indices_De_Falha_Bloco, ponto a ponto e camada a camada, sem arrays temporarios
    for k in range(Tensao_x.shape[0]):
        Sx, Sy, Sxy = Tensao_x[k], Tensao_y[k], Tensao_xy[k]
        Max_TX = Max_CX = Max_TY = Max_CY = Max_Corte = Max_TH = Max_Hoff = 0.0
        for c in range(M.shape[0]):
            Tensao_1  = M[c, 0, 0]*Sx + M[c, 0, 1]*Sy + M[c, 0, 2]*Sxy
            Tensao_2  = M[c, 1, 0]*Sx + M[c, 1, 1]*Sy + M[c, 1, 2]*Sxy
            Tensao_12 = M[c, 2, 0]*Sx + M[c, 2, 1]*Sy + M[c, 2, 2]*Sxy
            Inv_Xt, Inv_Xc, Inv_Yt, Inv_Yc, Inv_S = C[c, 0], C[c, 1], C[c, 2], C[c, 3], C[c, 4]

            IF_Tensao_X     = max(Tensao_1, 0.0)*Inv_Xt
            IF_Compressao_X = max(-Tensao_1, 0.0)*Inv_Xc
            IF_Tensao_Y     = max(Tensao_2, 0.0)*Inv_Yt
            IF_Compressao_Y = max(-Tensao_2, 0.0)*Inv_Yc
            IF_Corte        = abs(Tensao_12)*Inv_S

            f = (IF_Tensao_X**2 + IF_Compressao_X**2 + IF_Tensao_Y**2 + IF_Compressao_Y**2 + IF_Corte**2
                 - Tensao_2*(IF_Tensao_X*Inv_Xt - IF_Compressao_X*Inv_Xc))
            IF_Tsai_Hill = math.sqrt(max(f, 0.0))

            Linear = C[c, 5]*Tensao_1 + C[c, 6]*Tensao_2
            Quadratico = C[c, 7]*Tensao_1**2 + C[c, 8]*Tensao_2**2 + (Tensao_12*Inv_S)**2 + 2*C[c, 9]*Tensao_1*Tensao_2
            IF_Hoffman = max((Linear + math.sqrt(Linear**2 + 4*Quadratico))/2, 0.0)

            Max_TX, Max_CX = max(Max_TX, IF_Tensao_X), max(Max_CX, IF_Compressao_X)
            Max_TY, Max_CY = max(Max_TY, IF_Tensao_Y), max(Max_CY, IF_Compressao_Y)
            Max_Corte, Max_TH, Max_Hoff = max(Max_Corte, IF_Corte), max(Max_TH, IF_Tsai_Hill), max(Max_Hoff, IF_Hoffman)
        Indices[0, k], Indices[1, k], Indices[2, k], Indices[3, k] = Max_TX, Max_CX, Max_TY, Max_CY
        Indices[4, k], Indices[5, k], Indices[6, k] = Max_Corte, Max_TH, Max_Hoff

if USAR_NUMBA:
    #cache=True guarda o codigo compilado em __pycache__, para nao recompilar em cada execucao/processo
    _Indices_De_Falha_Compilado = njit(cache=True)(_Indices_De_Falha_Pontos)
