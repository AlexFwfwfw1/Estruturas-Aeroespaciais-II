from Constantes import *

import math
import numpy as np

from Configuration import NUMERO_DE_PONTOS


def Analise_Total(Propriadades_Seccao, Forcas, Momentos, Laminados, Forcas_Afilamento, Seccao, Calcular_Tensoes=True):
    #Vetorizado: as propriadades, forcas e momentos podem ser arrays com uma entrada por seccao
    Altura_Media, Diametro_Medio = Propriadades_Seccao.Geometria_Media
    Centroide_X, Centroide_Y = Propriadades_Seccao.Centroide
    I_xx, I_yy, Ixy = Propriadades_Seccao.Segundo_Momentos_De_Area
    Ex_1,Ex_2,Ex_3 = Propriadades_Seccao.Elasticidades
    T1,T2,A3 = Propriadades_Seccao.Espessuras
    
    A_total_i, A_Varrida = Propriadades_Seccao.Areas

    Laminado_1,Laminado_2,Laminado_3 = Laminados 
    
    Raio_Medio = Diametro_Medio/2
    
    X1,X2,X3,X4 = Propriadades_Seccao.Coordenadas_X
    Y1,Y2,Y3,Y4 = Propriadades_Seccao.Coordenadas_Y
    
    Sw, Px, Py = Forcas_Afilamento
    Sx, Sy, Sz = Forcas

    Forca_SX_W, Forca_SY_W = Sw
    Px_1, Px_2, Px_3, Px_4 = Px 
    Py_1, Py_2, Py_3, Py_4 = Py 
    Momento_X, Momento_Y = Momentos
    
    #Forca_SX_W = 0
    
    Constante_A_Direta = (Momento_Y / I_yy)
    Constante_B_Direta = (Momento_X / I_xx)
    
    Constante_A_Corte = -(Forca_SY_W / I_xx)
    Constante_B_Corte = -(Forca_SX_W / I_yy)

    #Coords_X,Coords_Y,Coords_Z = [],[],[]

    Qb3 = Ex_2 * (Constante_A_Corte*Raio_Medio*Y2*T2 + Constante_B_Corte*T2*(-0.5*Raio_Medio**2))
    Qb4 = Ex_3 * (Constante_A_Corte*A3*Y3 + Constante_B_Corte*A3*X3) +  Ex_1 * (Constante_A_Corte*(Altura_Media*Y3*T1 + T1*0.5*Altura_Media**2) + Constante_B_Corte*(T1*X3*Altura_Media)) +Qb3
    Qb1 = Ex_3 * (Constante_A_Corte*A3*Y4 + Constante_B_Corte*A3*X4) + Ex_1 * (Constante_A_Corte*(T1*Raio_Medio*Y1*math.pi + T1*(Raio_Medio**2)*(1-math.cos(math.pi))) + Constante_B_Corte*(-T1*(Raio_Medio**2)*math.sin(math.pi))) +Qb4
    Qb2 = Ex_3 * (Constante_A_Corte*A3*Y1 + Constante_B_Corte*A3*X1) + Ex_1 * (Constante_A_Corte*(T1*(Y1*Altura_Media - 0.5*Altura_Media**2) ) + Constante_B_Corte*(T1*X1*Altura_Media )) + Qb1
    QbC = Ex_3 * (Constante_A_Corte*A3*Y2 + Constante_B_Corte*A3*X2) +Ex_2 * (Constante_A_Corte*(T2*Y2*Raio_Medio) + Constante_B_Corte*(T2*(X2*Raio_Medio - 0.5*Raio_Medio**2))) +Qb2 

    I_C3 = Ex_2 * (Constante_A_Corte * T2 * 0.5 * Y2 * Raio_Medio**2 - T2 * Constante_B_Corte*(1/6) * Raio_Medio**3)
    I_34 = Ex_3 * (Constante_A_Corte*A3*Y3*Altura_Media + Constante_B_Corte*A3*X3*Altura_Media) + Ex_1 * (Constante_A_Corte * (T1 * Y3 * Altura_Media**2 * 0.5 + (1/6) * T1 * Altura_Media**3  ) + Constante_B_Corte * (T1 * X3 * 0.5 * Altura_Media**2  )) + Qb3 * Altura_Media 
    I_41 = Ex_3 * (Constante_A_Corte*A3 * Y4 * Raio_Medio * math.pi + Constante_B_Corte*A3 * X4 * Raio_Medio * math.pi) + Ex_1 * (Constante_A_Corte * (T1 * 0.5 * Raio_Medio**2 * Y1 * math.pi**2  + T1 * Raio_Medio**3 * math.pi ) + Constante_B_Corte * (-2* T1 * Raio_Medio**3 )) + Qb4 * math.pi * Raio_Medio
    I_12 = Ex_3 * (Constante_A_Corte* Y1 * A3 * Altura_Media + Constante_B_Corte*A3 * X1 * Altura_Media) + Ex_1 * (Constante_A_Corte * (T1 * 0.5 * Y1 * Altura_Media**2  - (1/6) * T1 * Altura_Media**3  ) + Constante_B_Corte * (0.5 * T1 * X1 * Altura_Media**2 )) + Qb1 * Altura_Media
    I_2C = Ex_3 * (Constante_A_Corte*A3 * Y2 * Raio_Medio + Constante_B_Corte*A3 * X2 * Raio_Medio) + Ex_2 * (Constante_A_Corte * (T2 * 0.5 * Y2 * Raio_Medio**2  ) + Constante_B_Corte * (0.5 * T2 * X2 * Raio_Medio**2  - (1/6) * T2 * Raio_Medio**3  )) + Qb2 * Raio_Medio
    #I_2C_ = Qb2*Raio_Medio - 0.166667*Constante_B_Corte*Ex_2*T2*Raio_Medio**3 + A3*Constante_B_Corte*Ex_2*Raio_Medio*X2 + 0.5*Constante_B_Corte*Ex_2*T2*X2*Raio_Medio**2 + A3*Constante_A_Corte*Ex_2*Raio_Medio*Y2 + (Constante_A_Corte*Ex_2*T2*Y2*Raio_Medio**2)/2

    #integração sentido horário (momentos anti-horarios positivos em torno do centro da semicircunferencia):
    # -1.2*Sx = I_total - 2*A_Varrida*qs_0_i + Soma_PxB + Soma_PyB
    I_total = - Altura_Media * I_C3 - Raio_Medio * I_34 - Raio_Medio * I_41 - Raio_Medio * I_12 - Altura_Media * I_2C

    PxBraço_1, PxBraço_2, PxBraço_3, PxBraço_4 = Px_1 * 0, Px_2 * Altura_Media , Px_3 * Altura_Media  , Px_4 * 0
    PyBraço_1, PyBraço_2, PyBraço_3, PyBraço_4 = Py_1 * Raio_Medio, Py_2 * Raio_Medio , Py_3 * (- Raio_Medio)  , Py_4 * (- Raio_Medio)
    Soma_PxB = PxBraço_1 + PxBraço_2 + PxBraço_3 + PxBraço_4
    Soma_PyB = PyBraço_1 + PyBraço_2 + PyBraço_3 + PyBraço_4

    qs_0_i = (Sx * 1.2 + I_total + Soma_PxB + Soma_PyB) / (2 * A_Varrida) 
    #qs_0_i = 0

    # TORSÃO E DEFLEXÃO 
    # Torção 
    G1 , G2 = Laminado_1.Gxy, Laminado_2.Gxy
    Taxa_Torcao = (I_C3 + I_2C) / (G2 * T2) + (I_34 + I_41 + I_12) / (G1 * T1)  + qs_0_i * ((2 * Altura_Media + math.pi * Raio_Medio) / (G1 * T1) + (2 * Raio_Medio) / (G2 * T2))
    Taxa_Torcao = Taxa_Torcao/(2*A_Varrida)
    # Deflexão
    Taxa_Deflecao = -Momento_X / I_xx
    if not Calcular_Tensoes:
        #So torcao e deflexao (os campos de tensoes so servem o teste de falha)
        return None, None, Taxa_Torcao, Taxa_Deflecao

    #Cada segmento e avaliado em NUMERO_DE_PONTOS pontos: arrays (Seccoes, Pontos).
    #Os valores por seccao passam a coluna, e o fluxo de corte no fim de cada segmento e o valor inicial do seguinte.
    (Raio_Medio, Altura_Media, Centroide_Y, Ex_1, Ex_2, Ex_3, T1, T2, A3, X1, X2, X3, X4, Y1, Y2, Y3, Y4,
     Constante_A_Direta, Constante_B_Direta, Constante_A_Corte, Constante_B_Corte, qs_0_i) = (np.reshape(Valor, (-1, 1)) for Valor in (
     Raio_Medio, Altura_Media, Centroide_Y, Ex_1, Ex_2, Ex_3, T1, T2, A3, X1, X2, X3, X4, Y1, Y2, Y3, Y4,
     Constante_A_Direta, Constante_B_Direta, Constante_A_Corte, Constante_B_Corte, qs_0_i))
    U = np.linspace(0, 1, NUMERO_DE_PONTOS)
    Forma = np.broadcast_shapes(Raio_Medio.shape, U.shape)
    Constante = lambda Valor: np.broadcast_to(Valor, Forma)

    #VIGA HORIZONTAL, MEIO ATE PONTA
    S = Raio_Medio*U
    X_A = -S
    Y_A = Constante(-Altura_Media - Centroide_Y)
    Fluxo_A = Ex_2 * (Constante_A_Corte*S*Y2*T2 + Constante_B_Corte*T2*(-0.5*S**2))
    Qb3 = Fluxo_A[:, -1:]

    #VIGA VERTICAL ESQUERDA
    S = Altura_Media*U
    X_B = Constante(-Raio_Medio)
    Y_B = -Altura_Media + S - Centroide_Y
    Fluxo_B = Ex_3*(Constante_A_Corte*A3*Y3 + Constante_B_Corte*A3*X3) + Ex_1 * (Constante_A_Corte*(S*Y3*T1 + T1*0.5*S**2) + Constante_B_Corte*(T1*X3*S)) + Qb3
    Qb4 = Fluxo_B[:, -1:]

    #VIGA SEMICIRCULO
    S = math.pi*U
    X_C = -Raio_Medio*np.cos(S)
    Y_C = Raio_Medio*np.sin(S) - Centroide_Y
    Fluxo_C = Ex_3*(Constante_A_Corte*A3*Y4 + Constante_B_Corte*A3*X4) + Ex_1 * (Constante_A_Corte*(T1*Raio_Medio*Y1*S + T1*(Raio_Medio**2)*(1-np.cos(S))) + Constante_B_Corte*(-T1*(Raio_Medio**2)*np.sin(S))) + Qb4
    Qb1 = Fluxo_C[:, -1:]

    #VIGA VERTICAL DIREITA
    S = Altura_Media*U
    X_D = Constante(Raio_Medio)
    Y_D = -S - Centroide_Y
    Fluxo_D = Ex_3*(Constante_A_Corte*A3*Y1 + Constante_B_Corte*A3*X1) + Ex_1 * (Constante_A_Corte*(T1*(Y1*S - 0.5*S**2)) + Constante_B_Corte*(T1*X1*S)) + Qb1
    Qb2 = Fluxo_D[:, -1:]

    #VIGA HORIZONTAL DA PONTA ATE O MEIO
    S = Raio_Medio*U
    X_E = -S + Raio_Medio
    Y_E = Constante(-Altura_Media - Centroide_Y)
    Fluxo_E = Ex_3*(Constante_A_Corte*A3*Y2 + Constante_B_Corte*A3*X2) + Ex_2 * (Constante_A_Corte*(T2*Y2*S) + Constante_B_Corte*(T2*(X2*S - 0.5*S**2))) + Qb2

    #Laminado 1: paredes verticais e semicirculo. Laminado 2: viga horizontal.
    X_1, Y_1 = np.concatenate((X_B, X_C, X_D), axis=1), np.concatenate((Y_B, Y_C, Y_D), axis=1)
    X_2, Y_2 = np.concatenate((X_A, X_E), axis=1), np.concatenate((Y_A, Y_E), axis=1)
    Tensao_Direta_1 = Ex_1 * (Constante_A_Direta*X_1 + Constante_B_Direta*Y_1)
    Tensao_Direta_2 = Ex_2 * (Constante_A_Direta*X_2 + Constante_B_Direta*Y_2)
    Tensao_de_Corte_1 = (np.concatenate((Fluxo_B, Fluxo_C, Fluxo_D), axis=1) + qs_0_i)/T1
    Tensao_de_Corte_2 = (np.concatenate((Fluxo_A, Fluxo_E), axis=1) + qs_0_i)/T2

    #O teste de falha e feito no Main. Cada array tem forma (Seccoes, Pontos)
    Tensoes_1 = (Tensao_Direta_1, Tensao_de_Corte_1, X_1, Y_1)
    Tensoes_2 = (Tensao_Direta_2, Tensao_de_Corte_2, X_2, Y_2)
    return Tensoes_1, Tensoes_2, Taxa_Torcao, Taxa_Deflecao
