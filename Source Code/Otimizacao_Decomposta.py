"""Otimizacao por decomposicao: dimensionamento (numero de camadas) por fora, angulos por dentro.

O custo F = 0.6*Massa + 0.004*Custo so depende do numero de camadas de cada material e da area dos tensores;
os angulos so decidem se o design e admissivel. Assim:

  1. Enumeram-se todos os dimensionamentos da pele por ordem crescente de F. Cada laminado de pele tem pares
     +-theta de cada material e, opcionalmente, uma camada unica a 0 ou 90 graus (o laminado continua
     balanceado e pode ter um numero impar de camadas). Calcular F nao precisa de nenhuma analise estrutural.
  2. Para cada dimensionamento procuram-se angulos (um por par, continuos; a camada unica experimenta 0 e 90)
     que o tornem admissivel, com tensores no maximo de area que ainda o deixa mais barato do que o melhor
     design ja encontrado.
  3. Se for admissivel, reduz-se a area dos tensores ao minimo (bissecao) e o design passa a ser o melhor.
  4. Para quando o proximo dimensionamento ja custa mais do que o melhor design: e esse o resultado.

Cortes antes da procura de angulos (cada um custa 1 analise):
  - Deflexao: com toda a pele a 0 graus e os tensores no maximo de area do material mais rigido a rigidez
    a flexao e maxima, logo se a deflexao falha assim falha com quaisquer angulos. E um limite exato.
  - Torcao: a torcao com toda a pele a +-45 NAO e um limite (outros angulos chegaram a torcer ~10% menos).
    Corta-se so quando a margem de torcao a +-45 e maior que FOLGA_TORCAO (por defeito 0.25, i.e. os angulos
    teriam de reduzir a torcao mais de 20%). E uma heuristica.

Relaxacao de rigidez antes da procura completa: a torcao e a deflexao so dependem de Ex, Gxy, espessura e densidade
de cada laminado, e num laminado balanceado os angulos so entram por V1 = media de cos(2 theta) e V3 = media de
cos(4 theta) de cada material (parametros de laminacao). As medias possiveis estao no conjunto convexo
2 V1^2 - 1 <= V3 <= 1 (as camadas unicas, entre 0 e 90 graus, em V3 = 1), onde as margens sao suaves e quase
convexas: o SLSQP resolve min(pior margem de rigidez) em ~100 avaliacoes. Se nem a relaxacao e admissivel, nenhum
conjunto de angulos (nem orientacao das camadas unicas) e, e a pele e rejeitada sem a procura completa.

Garantia (honesta): a procura de angulos e local (Nelder-Mead com varios arranques), logo um dimensionamento
que so e admissivel numa regiao muito estreita de angulos pode escapar. Como a area dos tensores e continua,
esse dimensionamento tende a ser encontrado com um pouco mais de tensor, pelo que a perda e pequena.

Uso:
    python Otimizacao_Decomposta.py
    python Otimizacao_Decomposta.py --max-pares 10 --processos 8 --folga-torcao 0.25
    python Otimizacao_Decomposta.py --sem-camada-unica      #so pares +-theta (numero par de camadas)
"""
import argparse
import itertools
import json
import math
import os
import time
from multiprocessing import Pool, cpu_count

import numpy as np
from scipy.optimize import minimize

import Analise_Estrutural
import Configuration
import Main
import Massa_E_Custo
import Materiais
import Plotting_Lib
from Constantes import ESPESSURA_CAMADA
from Definicao_Laminado import Laminado_Class, Grupos_Balanceados, Obter_Matriz_K_Barra

#Sem plots durante a otimizacao
Main.Plotting = False

MATERIAIS = Materiais.Materials_List
MATERIAL_MAIS_RIGIDO = int(np.argmax([Material.E1 for Material in MATERIAIS]))
AREA_TENSOR_MAX = 2e-4          #m^2 por tensor
TOLERANCIA = 1.5e-3             #margem exigida na malha da procura (cobre o erro da malha grosseira)
AVALIACOES_POR_ARRANQUE = 300
ARRANQUES = 3
MARGEM_DESISTIR = 0.1        #se um arranque inteiro nao desce desta margem, nao se tentam os outros
PONTOS_RIGIDEZ = 3           #torcao e deflexao nao dependem dos pontos por segmento (so o teste de falha)
ANGULOS_CAMADA_UNICA = (0.0, 90.0)
PASTA_RESULTADOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Results")


class Pele:
    """Dimensionamento e orientacao fixa da pele: pares +-theta por material em cada laminado e a camada unica
    de cada laminado, (material, angulo) ou None. Os angulos dos pares ficam de fora (sao a variavel da procura)."""
    def __init__(self, Pares_1, Pares_2, Unica_1=None, Unica_2=None):
        self.Pares_1, self.Pares_2 = np.asarray(Pares_1, dtype=int), np.asarray(Pares_2, dtype=int)
        self.Unicas = tuple(None if U is None else (int(U[0]), float(U[1])) for U in (Unica_1, Unica_2))

    def N_Pares(self):
        return int(self.Pares_1.sum() + self.Pares_2.sum())

    def Com_Unicas(self, Angulo_1, Angulo_2):
        """A mesma pele com as camadas unicas (as que existem) nos angulos dados."""
        Unicas = [None if U is None else (U[0], A) for U, A in zip(self.Unicas, (Angulo_1, Angulo_2))]
        return Pele(self.Pares_1, self.Pares_2, *Unicas)

    def Orientacoes(self):
        """Todas as orientacoes (0 ou 90 graus) das camadas unicas."""
        Opcoes = [ANGULOS_CAMADA_UNICA if U is not None else (0.0,) for U in self.Unicas]
        return [self.Com_Unicas(*Angulos) for Angulos in itertools.product(*Opcoes)]

    def Camadas_Por_Material(self):
        Identidade = np.eye(len(MATERIAIS), dtype=int)
        return tuple(2*Pares + (Identidade[U[0]] if U is not None else 0)
                     for Pares, U in ((self.Pares_1, self.Unicas[0]), (self.Pares_2, self.Unicas[1])))

    def Descrever(self):
        Texto = f"{self.Pares_1.tolist()} {self.Pares_2.tolist()} pares (HS, HM, G)"
        for i, U in enumerate(self.Unicas, 1):
            if U is not None:
                Texto += f", unica {i}: {MATERIAIS[U[0]].Name} a {U[1]:g}"
        return Texto


class Design:
    """Pele (pares +-theta e camadas unicas), um angulo por par, e os tensores (material, area)."""
    def __init__(self, Pares_1, Pares_2, Angulos, Material_Tensor, Area_Tensor, Unica_1=None, Unica_2=None):
        self.Pele = Pele(Pares_1, Pares_2, Unica_1, Unica_2)
        self.Pares_1, self.Pares_2 = self.Pele.Pares_1, self.Pele.Pares_2
        self.Angulos = np.asarray(Angulos, dtype=float)
        self.Material_Tensor, self.Area_Tensor = int(Material_Tensor), float(Area_Tensor)

    @classmethod
    def Da_Pele(cls, P, Angulos, Material_Tensor, Area_Tensor):
        return cls(P.Pares_1, P.Pares_2, Angulos, Material_Tensor, Area_Tensor, *P.Unicas)

    def Materiais_Pares(self, Pares):
        return Materiais_Pares(Pares)

    def Laminados(self):
        N_1 = self.Pares_1.sum()
        Grupos = []
        for Pares, Angulos, Unica in ((self.Pares_1, self.Angulos[:N_1], self.Pele.Unicas[0]),
                                      (self.Pares_2, self.Angulos[N_1:], self.Pele.Unicas[1])):
            Grupos_Lam = sum((Grupos_Balanceados(float(Angulo), MATERIAIS[m], 1)
                              for m, Angulo in zip(self.Materiais_Pares(Pares), Angulos)), [])
            if Unica is not None:
                Grupos_Lam.append((Unica[1], MATERIAIS[Unica[0]], 1))
            Grupos.append(Grupos_Lam)
        #Tensores: uma camada a 0 graus, com largura tal que a area e Area_Tensor (area 0 = sem tensores)
        Grupos.append([(0.0, MATERIAIS[self.Material_Tensor], 1)])
        return tuple(Laminado_Class.De_Grupos(G, Nome) for G, Nome in zip(Grupos, Main.LAMINADOS_NOMES))

    def Largura_Tensor(self):
        return self.Area_Tensor/ESPESSURA_CAMADA

    def Avaliar(self, Testar_Falha=True):
        return Main.Avaliar_Laminados(self.Laminados(), self.Largura_Tensor(), Testar_Falha)

    def F(self):
        Tensor = np.eye(len(MATERIAIS))[self.Material_Tensor]
        return float(Massa_E_Custo.Funcao_Minimo_Vetorizada(*self.Pele.Camadas_Por_Material(), Tensor, self.Largura_Tensor()))

    def Para_Dict(self):
        Unica_1, Unica_2 = (None if U is None else list(U) for U in self.Pele.Unicas)
        return {"Pares_1": self.Pares_1.tolist(), "Pares_2": self.Pares_2.tolist(), "Angulos": self.Angulos.tolist(),
                "Material_Tensor": self.Material_Tensor, "Area_Tensor": self.Area_Tensor,
                "Unica_1": Unica_1, "Unica_2": Unica_2}


def Custo_Tensor_Por_Area(Material):
    """F por m^2 de area de cada tensor (F e linear na area)."""
    Tensor = np.eye(len(MATERIAIS))[Material]
    Pele_Qualquer = np.array([2, 0, 0])
    return float(Massa_E_Custo.Funcao_Minimo_Vetorizada(Pele_Qualquer, Pele_Qualquer, Tensor, 1/ESPESSURA_CAMADA)
                 - Massa_E_Custo.Funcao_Minimo_Vetorizada(Pele_Qualquer, Pele_Qualquer, Tensor, 0.0))


def Margem_Maxima(P, Angulos, Material_Tensor, Area_Tensor, Tolerancia_Resistencia=0.0):
    Resultado = Design.Da_Pele(P, Angulos, Material_Tensor, Area_Tensor).Avaliar()
    Margens = Resultado.Margens()
    if Tolerancia_Resistencia:
        Margens = Margens + np.array([Tolerancia_Resistencia, 0.0, 0.0])
    return Margens.max(), Resultado


# Rigidez por parametros de laminacao
#A torcao e a deflexao so dependem de Ex, Gxy, espessura e densidade de cada laminado. Num laminado balanceado
#(A16 = A26 = 0) a matriz A de cada material depende dos angulos so por V1 = media de cos(2 theta) e
#V3 = media de cos(4 theta), com os invariantes U1..U5 do material:
#    A11 ~ U1 + U2 V1 + U3 V3,  A22 ~ U1 - U2 V1 + U3 V3,  A12 ~ U4 - U3 V3,  A66 ~ U5 - U3 V3
#Assim a rigidez calcula-se sem construir Laminado_Class, e a procura de rigidez faz-se em (V1, V3) por material.

def _Invariantes(Material):
    K, _ = Obter_Matriz_K_Barra(Material, 0.0)
    Q11, Q22, Q12, Q66 = K[0, 0], K[1, 1], K[0, 1], K[2, 2]
    return ((3*Q11 + 3*Q22 + 2*Q12 + 4*Q66)/8, (Q11 - Q22)/2, (Q11 + Q22 - 2*Q12 - 4*Q66)/8,
            (Q11 + Q22 + 6*Q12 - 4*Q66)/8, (Q11 + Q22 - 2*Q12 + 4*Q66)/8)

INVARIANTES = [_Invariantes(Material) for Material in MATERIAIS]


class Laminado_Rigidez:
    """O que a analise de torcao e deflexao usa de um laminado balanceado: Ex, Gxy, espessura e densidade.
    Camadas: (material, numero de camadas, V1, V3) com V1, V3 as medias de cos(2 theta) e cos(4 theta) dessas camadas."""
    Cancelar = False
    def __init__(self, Camadas):
        S11 = S22 = S12 = S66 = Massa = 0.0
        N = 0
        for m, n, V1, V3 in Camadas:
            U1, U2, U3, U4, U5 = INVARIANTES[m]
            S11 += n*(U1 + U2*V1 + U3*V3)
            S22 += n*(U1 - U2*V1 + U3*V3)
            S12 += n*(U4 - U3*V3)
            S66 += n*(U5 - U3*V3)
            N += n
            Massa += n*MATERIAIS[m].rho
        self.Ex = (S11 - S12**2/S22)/N
        self.Gxy = S66/N
        self.Espessura_Total = N*ESPESSURA_CAMADA
        self.rho_Medio = Massa/N


_LAMINADOS_TENSOR = {}
def Laminado_Tensor(Material):
    """Tensor (uma camada a 0 graus do material), construido uma vez por material."""
    if Material not in _LAMINADOS_TENSOR:
        _LAMINADOS_TENSOR[Material] = Laminado_Class.De_Grupos([(0.0, MATERIAIS[Material], 1)], Main.LAMINADOS_NOMES[2])
    return _LAMINADOS_TENSOR[Material]


def Materiais_Pares(Pares):
    return [m for m in range(len(MATERIAIS)) for _ in range(Pares[m])]


def Camada_Unica(Unica):
    return [] if Unica is None else [(Unica[0], 1, math.cos(math.radians(2*Unica[1])), math.cos(math.radians(4*Unica[1])))]


def Camadas_Da_Pele(P, Angulos):
    """Camadas (material, n, V1, V3) de cada laminado de pele com estes angulos dos pares (exato)."""
    N_1 = P.Pares_1.sum()
    return tuple([(m, 2, math.cos(math.radians(2*a)), math.cos(math.radians(4*a))) for m, a in zip(Materiais_Pares(Pares), Ang)]
                 + Camada_Unica(Unica)
                 for Pares, Ang, Unica in ((P.Pares_1, Angulos[:N_1], P.Unicas[0]), (P.Pares_2, Angulos[N_1:], P.Unicas[1])))


def Margens_Camadas(Camadas_1, Camadas_2, Material_Tensor, Area_Tensor):
    """Margens [-inf, torcao, deflexao] sem teste de falha, com PONTOS_RIGIDEZ pontos por segmento."""
    Laminados = (Laminado_Rigidez(Camadas_1), Laminado_Rigidez(Camadas_2), Laminado_Tensor(Material_Tensor))
    Pontos = Analise_Estrutural.NUMERO_DE_PONTOS
    Analise_Estrutural.NUMERO_DE_PONTOS = PONTOS_RIGIDEZ
    try:
        return Main.Avaliar_Laminados(Laminados, Area_Tensor/ESPESSURA_CAMADA, Testar_Falha=False).Margens()
    finally:
        Analise_Estrutural.NUMERO_DE_PONTOS = Pontos


def Margens_Rigidez(P, Angulos, Material_Tensor, Area_Tensor):
    """So torcao e deflexao destes angulos (sem teste de falha): [-inf, torcao, deflexao]."""
    return Margens_Camadas(*Camadas_Da_Pele(P, Angulos), Material_Tensor, Area_Tensor)


def N_Variaveis_Pares(P):
    return 2*(np.count_nonzero(P.Pares_1) + np.count_nonzero(P.Pares_2))


def Camadas_Relaxadas(P, V, Unicas_Livres=False):
    """V tem (V1, V3) por material com pares em cada laminado, no conjunto convexo 2 V1^2 - 1 <= V3 <= 1, que contem
    as medias (V1, V3) de qualquer numero de pares +-theta (a fronteira inferior e todos os pares a um so angulo).
    Com Unicas_Livres, cada camada unica tem tambem V1 livre em [-1, 1] com V3 = 1, que contem 0 (V1 = 1) e 90 graus
    (V1 = -1). E uma relaxacao: se nela nao ha rigidez admissivel, nao ha angulos (nem orientacoes) admissiveis."""
    Camadas, i, j = [], 0, N_Variaveis_Pares(P)
    for Pares, Unica in ((P.Pares_1, P.Unicas[0]), (P.Pares_2, P.Unicas[1])):
        Camadas_Lam = []
        for m in np.flatnonzero(Pares):
            Camadas_Lam.append((int(m), 2*int(Pares[m]), V[i], V[i + 1]))
            i += 2
        if Unica is not None and Unicas_Livres:
            Camadas_Lam.append((Unica[0], 1, V[j], 1.0))
            j += 1
        else:
            Camadas_Lam += Camada_Unica(Unica)
        Camadas.append(Camadas_Lam)
    return Camadas


def Angulos_Da_Relaxacao(P, V):
    """Angulos dos pares a partir de um ponto da relaxacao: cada par de um material e laminado a theta = acos(V1)/2."""
    Angulos, i = [], 0
    for Pares in (P.Pares_1, P.Pares_2):
        Theta = {}
        for m in np.flatnonzero(Pares):
            Theta[m] = math.degrees(math.acos(min(max(V[i], -1.0), 1.0)))/2
            i += 2
        Angulos += [Theta[m] for m in Materiais_Pares(Pares)]
    return np.array(Angulos, dtype=float)


def Procurar_Rigidez(P, Material_Tensor, Area_Tensor, Unicas_Livres=False):
    """Relaxacao de rigidez: min t com margem de torcao <= t e de deflexao <= t, sobre (V1, V3) de cada material e
    laminado e fracao de area do tensor em [0, 1] (SLSQP; o conjunto e convexo). Para no primeiro ponto admissivel.
    Devolve (angulos de arranque ou None, area encontrada, melhor margem, avaliacoes)."""
    K_Pares = N_Variaveis_Pares(P)
    N_Livres = sum(U is not None for U in P.Unicas) if Unicas_Livres else 0
    N_Area = 1 if Area_Tensor > 0 else 0
    K = K_Pares + N_Livres + N_Area
    Melhor = {"Margem": np.inf, "N": 0}
    def Margens(V):
        Melhor["N"] += 1
        Area = V[K_Pares + N_Livres]*Area_Tensor if N_Area else Area_Tensor
        M = Margens_Camadas(*Camadas_Relaxadas(P, V[:K_Pares + N_Livres], Unicas_Livres), Material_Tensor, Area)[1:]
        Dentro = (all(V[i + 1] <= 1 + 1e-12 and V[i + 1] >= 2*V[i]**2 - 1 - 1e-12 for i in range(0, K_Pares, 2))
                  and all(abs(v) <= 1 + 1e-12 for v in V[K_Pares:K_Pares + N_Livres])
                  and (not N_Area or (-1e-12 <= V[K_Pares + N_Livres] <= 1 + 1e-12)))
        if Dentro and M.max() < Melhor["Margem"]:
            Melhor["Margem"] = M.max()
            if M.max() <= 0.0:
                raise Parar(np.array(V[:K_Pares]), min(max(Area, 0.0), Area_Tensor))
        return M
    try:
        if K == 0:
            Margens([])
            return None, Area_Tensor, Melhor["Margem"], 1
        #Arranque: pares a +-45 (V1 = 0, V3 = -1), camadas unicas a 0 graus e tensor na area maxima
        V0 = np.array([0.0, -1.0]*(K_Pares//2) + [1.0]*N_Livres + ([1.0] if N_Area else []))
        X0 = np.append(V0, Margens(V0).max())
        Restricoes = [
            {"type": "ineq", "fun": lambda X: X[K] - Margens(X[:K])},
        ]
        if K_Pares:
            Restricoes.append({"type": "ineq", "fun": lambda X: np.array([X[i + 1] - 2*X[i]**2 + 1 for i in range(0, K_Pares, 2)]),
                               "jac": lambda X: np.array([np.eye(K + 1)[i + 1] - 4*X[i]*np.eye(K + 1)[i] for i in range(0, K_Pares, 2)])})
        Limites = [(-1.0, 1.0)]*(K_Pares + N_Livres) + ([(0.0, 1.0)] if N_Area else []) + [(None, None)]
        minimize(lambda X: X[K], X0, jac=lambda X: np.eye(K + 1)[K], method="SLSQP", bounds=Limites,
                 constraints=Restricoes, options=dict(maxiter=60, ftol=1e-6, eps=1e-6))
    except Parar as Admissivel:
        return Angulos_Da_Relaxacao(P, Admissivel.args[0]), Admissivel.args[1], Melhor["Margem"], Melhor["N"]
    return None, Area_Tensor, Melhor["Margem"], Melhor["N"]


class Parar(Exception):
    pass


def Procurar_Angulos(P, Material_Tensor, Area_Tensor, Arranques, Avaliacoes=AVALIACOES_POR_ARRANQUE, Semente=0, Tolerancia_Resistencia=TOLERANCIA):
    """Nelder-Mead a minimizar a pior margem, com varios arranques. Para no primeiro conjunto de angulos admissivel.
    Devolve (angulos admissiveis ou None, melhor angulo, melhor margem, resultado do melhor, numero de avaliacoes)."""
    N = P.N_Pares()
    if N == 0:
        #So camadas unicas: nao ha angulos a procurar
        Margem, Resultado = Margem_Maxima(P, np.zeros(0), Material_Tensor, Area_Tensor, Tolerancia_Resistencia)
        Angulos = np.zeros(0)
        return (Angulos if Margem <= 0.0 else None), Angulos, Margem, Resultado, 1
    Melhor = {"Margem": np.inf, "Angulos": None, "Resultado": None, "N": 0}
    def Objetivo(Angulos):
        Melhor["N"] += 1
        Angulos = np.clip(Angulos, 0, 90)
        Margem, Resultado = Margem_Maxima(P, Angulos, Material_Tensor, Area_Tensor, Tolerancia_Resistencia)
        if Margem < Melhor["Margem"]:
            Melhor.update(Margem=Margem, Angulos=Angulos, Resultado=Resultado)
        if Margem <= 0.0:
            raise Parar
        return Margem
    for Inicio in Arranques:
        try:
            minimize(Objetivo, np.asarray(Inicio, dtype=float)[:N], method="Nelder-Mead", bounds=[(0, 90)]*N,
                     options=dict(maxfev=Avaliacoes, initial_simplex=Simplex_Inicial(Inicio[:N])))
        except Parar:
            return Melhor["Angulos"], Melhor["Angulos"], Melhor["Margem"], Melhor["Resultado"], Melhor["N"]
        if Melhor["Margem"] > MARGEM_DESISTIR:
            break
    return None, Melhor["Angulos"], Melhor["Margem"], Melhor["Resultado"], Melhor["N"]


def Simplex_Inicial(Inicio, Passo=15.0):
    #Simplex grande (passos de 15 graus) para explorar, refletido para dentro de [0, 90]
    Inicio = np.asarray(Inicio, dtype=float)
    Simplex = [Inicio]
    for i in range(len(Inicio)):
        Ponto = Inicio.copy()
        Ponto[i] = Ponto[i] + Passo if Ponto[i] + Passo <= 90 else Ponto[i] - Passo
        Simplex.append(Ponto)
    return np.array(Simplex)


def Arranques_Padrao(N, Semente):
    Gerador = np.random.default_rng(Semente)
    Arranques = [np.full(N, 45.0), np.linspace(15, 60, N) if N > 1 else np.full(N, 30.0)]
    while len(Arranques) < ARRANQUES:
        Arranques.append(Gerador.uniform(0, 90, N))
    return Arranques[:ARRANQUES]


def Areas_Maximas(F_Limite, F_Pele):
    """Area maxima de tensor, por material, que ainda deixa o design mais barato que F_Limite."""
    return [max(0.0, min(AREA_TENSOR_MAX, (F_Limite - F_Pele)/Custo_Tensor_Por_Area(m))) if np.isfinite(F_Limite) else AREA_TENSOR_MAX
            for m in range(len(MATERIAIS))]


def Dimensionar_Tensores(P, Area_Max, Folga_Torcao, Semente, Verificar_Torcao=True):
    """Para uma pele com orientacao fixa das camadas unicas: corte de torcao, procura de angulos e area minima
    do tensor. Devolve (Design admissivel ou None, estado, avaliacoes, melhor margem)."""
    N = P.N_Pares()
    Avaliacoes = 0
    if Verificar_Torcao:
        #Corte 2 (heuristico): torcao com os pares todos a +-45 graus
        Margens = Margens_Rigidez(P, np.full(N, 45.0), MATERIAL_MAIS_RIGIDO, 0.0)
        Avaliacoes += 1
        if Margens[1] > Folga_Torcao:
            return None, "Corte_Torcao", Avaliacoes, Margens.max()

    #Relaxacao: so torcao e deflexao, nos parametros de laminacao e area do tensor em [0, Area_Max].
    #Se nem assim ha rigidez admissivel, nao ha angulos admissiveis (ver Camadas_Relaxadas)
    Angulos_Rigidez, Area_Rigidez, Margem, N_Aval = Procurar_Rigidez(P, MATERIAL_MAIS_RIGIDO, Area_Max[MATERIAL_MAIS_RIGIDO])
    Avaliacoes += N_Aval
    if Angulos_Rigidez is None:
        return None, "Inadmissivel", Avaliacoes, Margem
    Arranques = [Angulos_Rigidez] + Arranques_Padrao(N, Semente)[:ARRANQUES - 1]

    #Procura de angulos com o tensor mais rigido; outros materiais so se o que falha e a resistencia dos tensores
    Ordem = [MATERIAL_MAIS_RIGIDO] + [m for m in range(len(MATERIAIS)) if m != MATERIAL_MAIS_RIGIDO]
    Area_Inicial = None
    for Material in Ordem:
        Area_Teste = Area_Max[Material]
        Angulos, _, Margem, Resultado, N_Aval = Procurar_Angulos(P, Material, Area_Teste, Arranques)
        Avaliacoes += N_Aval
        if Angulos is None and Material == MATERIAL_MAIS_RIGIDO and Area_Rigidez < Area_Teste and Resultado.Margens()[1] > 0:
            Area_Teste = Area_Rigidez
            Angulos, _, Margem, Resultado, N_Aval = Procurar_Angulos(P, Material, Area_Teste, Arranques)
            Avaliacoes += N_Aval
        if Angulos is not None:
            Area_Inicial = Area_Teste
            break
        if Resultado.Laminado_Critico != "Laminado_3" or Resultado.Margens()[0] < max(Resultado.Margens()[1:]):
            return None, "Inadmissivel", Avaliacoes, Margem
    else:
        return None, "Inadmissivel", Avaliacoes, np.inf

    #Admissivel: reduzir a area do tensor ao minimo (bissecao, angulos reaproveitados como arranque)
    Area_Admissivel, Angulos_Admissiveis = Area_Inicial, Angulos
    if Area_Admissivel > 0.0:
        Angulos_Zero, *_, N_Aval = Procurar_Angulos(P, Material, 0.0, [Angulos], Avaliacoes=200)
        Avaliacoes += N_Aval
        if Angulos_Zero is not None:
            Area_Admissivel, Angulos_Admissiveis = 0.0, Angulos_Zero
        else:
            Area_Inadmissivel = 0.0
            while Area_Admissivel - Area_Inadmissivel > 0.01*Area_Admissivel:
                Area = (Area_Admissivel + Area_Inadmissivel)/2
                Angulos_Novos, *_, N_Aval = Procurar_Angulos(P, Material, Area, [Angulos_Admissiveis], Avaliacoes=150)
                Avaliacoes += N_Aval
                if Angulos_Novos is not None:
                    Area_Admissivel, Angulos_Admissiveis = Area, Angulos_Novos
                else:
                    Area_Inadmissivel = Area
    return Design.Da_Pele(P, Angulos_Admissiveis, Material, Area_Admissivel), "Admissivel", Avaliacoes, 0.0


def Avaliar_Candidato(Argumentos):
    """Trabalho de um processo: um dimensionamento da pele e o F maximo admissivel (o melhor ate agora)."""
    Pares_1, Pares_2, Material_Unica_1, Material_Unica_2, F_Pele, F_Incumbente, Folga_Torcao, Pontos, Semente = Argumentos
    Analise_Estrutural.NUMERO_DE_PONTOS = Pontos
    Unicas = [None if m < 0 else (m, 0.0) for m in (Material_Unica_1, Material_Unica_2)]
    P = Pele(Pares_1, Pares_2, *Unicas)
    Avaliacoes = 0

    #Corte 1 (exato): deflexao com a pele toda a 0 graus (camadas unicas incluidas) e o tensor mais rigido no maximo
    Area_Max = Areas_Maximas(F_Incumbente, F_Pele)
    Margens = Margens_Rigidez(P.Com_Unicas(0.0, 0.0), np.zeros(P.N_Pares()), MATERIAL_MAIS_RIGIDO, Area_Max[MATERIAL_MAIS_RIGIDO])
    Avaliacoes += 1
    if Margens[2] > 0:
        return {"Estado": "Corte_Deflexao", "Avaliacoes": Avaliacoes}

    #Corte 2 (heuristico, ver Dimensionar_Tensores) para cada orientacao das camadas unicas (sem tensores, menor torcao)
    Orientacoes = []
    for P_Orientada in P.Orientacoes():
        Avaliacoes += 1
        if Margens_Rigidez(P_Orientada, np.full(P.N_Pares(), 45.0), MATERIAL_MAIS_RIGIDO, 0.0)[1] <= Folga_Torcao:
            Orientacoes.append(P_Orientada)
    if not Orientacoes:
        return {"Estado": "Corte_Torcao", "Avaliacoes": Avaliacoes}
    #Com mais de uma orientacao, uma so relaxacao com as camadas unicas livres entre 0 e 90 graus cobre todas
    if len(Orientacoes) > 1:
        Angulos_Rigidez, _, Margem, N_Aval = Procurar_Rigidez(P, MATERIAL_MAIS_RIGIDO, Area_Max[MATERIAL_MAIS_RIGIDO], Unicas_Livres=True)
        Avaliacoes += N_Aval
        if Angulos_Rigidez is None:
            return {"Estado": "Inadmissivel", "Avaliacoes": Avaliacoes, "Margem": Margem}

    #Cada orientacao das camadas unicas; depois do primeiro admissivel, so se aceita o que for mais barato
    Melhor, Estados, Margem = None, [], np.inf
    for P_Orientada in Orientacoes:
        F_Limite = min(F_Incumbente, Melhor.F()) if Melhor is not None else F_Incumbente
        if Melhor is not None and F_Limite <= F_Pele + 1e-12:
            break
        Novo, Estado, N_Aval, Margem_Nova = Dimensionar_Tensores(P_Orientada, Areas_Maximas(F_Limite, F_Pele), Folga_Torcao, Semente, Verificar_Torcao=False)
        Avaliacoes += N_Aval
        Estados.append(Estado)
        Margem = min(Margem, Margem_Nova)
        if Novo is not None and (Melhor is None or Novo.F() < Melhor.F()):
            Melhor = Novo
    if Melhor is None:
        Estado = "Corte_Torcao" if all(E == "Corte_Torcao" for E in Estados) else "Inadmissivel"
        return {"Estado": Estado, "Avaliacoes": Avaliacoes, "Margem": Margem}
    return {"Estado": "Admissivel", "Avaliacoes": Avaliacoes, "Design": Melhor.Para_Dict(), "F": Melhor.F()}


def Enumerar_Peles(Max_Pares, Camada_Unica=True):
    """Todos os dimensionamentos da pele, ordenados por F da pele sem tensores. Cada laminado: pares por material
    (no maximo Max_Pares no total) e o material da camada unica (-1 = sem camada unica).
    Devolve (Pares_1, Unica_1, Pares_2, Unica_2, F)."""
    Vetores = np.array([v for v in itertools.product(range(Max_Pares + 1), repeat=len(MATERIAIS)) if sum(v) <= Max_Pares])
    Unicas = np.arange(-1, len(MATERIAIS)) if Camada_Unica else np.array([-1])
    Pares = np.repeat(Vetores, len(Unicas), axis=0)
    Unica = np.tile(Unicas, len(Vetores))
    Camadas = 2*Pares + np.where(Unica[:, None] >= 0, np.eye(len(MATERIAIS), dtype=int)[Unica], 0)
    Validos = Camadas.sum(axis=1) > 0
    Pares, Unica, Camadas = Pares[Validos], Unica[Validos], Camadas[Validos]
    Sem_Tensor = np.eye(len(MATERIAIS))[0]
    F = Massa_E_Custo.Funcao_Minimo_Vetorizada(Camadas[:, None, :], Camadas[None, :, :], Sem_Tensor, 0.0)
    Ordem = np.argsort(F, axis=None, kind="stable")
    I, J = np.unravel_index(Ordem, F.shape)
    return Pares[I], Unica[I], Pares[J], Unica[J], F[I, J]


def Verificar(Design_Dict):
    """Verificacao final com a malha completa. Se falhar, volta a procurar angulos na malha completa."""
    Analise_Estrutural.NUMERO_DE_PONTOS = Configuration.NUMERO_DE_PONTOS
    D = Design(**Design_Dict)
    Margem, _ = Margem_Maxima(D.Pele, D.Angulos, D.Material_Tensor, D.Area_Tensor)
    if Margem <= 0:
        return D
    Angulos, *_ = Procurar_Angulos(D.Pele, D.Material_Tensor, D.Area_Tensor, [D.Angulos], Avaliacoes=400, Tolerancia_Resistencia=0.0)
    return None if Angulos is None else Design.Da_Pele(D.Pele, Angulos, D.Material_Tensor, D.Area_Tensor)


def Descrever(D):
    Resultado = D.Avaliar()
    Linhas = []
    N_1 = D.Pares_1.sum()
    for Nome, Pares, Angulos, Unica, Camadas in (("Laminado_1", D.Pares_1, D.Angulos[:N_1], D.Pele.Unicas[0], D.Pele.Camadas_Por_Material()[0]),
                                                 ("Laminado_2", D.Pares_2, D.Angulos[N_1:], D.Pele.Unicas[1], D.Pele.Camadas_Por_Material()[1])):
        Linhas.append(f"{Nome}: {Camadas.sum()} camadas")
        for m, Angulo in sorted(zip(D.Materiais_Pares(Pares), Angulos), key=lambda x: -x[1]):
            Linhas.append(f"    +-{Angulo:5.2f} graus  {MATERIAIS[m].Name}")
        if Unica is not None:
            Linhas.append(f"    {Unica[1]:7.2f} graus  {MATERIAIS[Unica[0]].Name}  (camada unica)")
    if D.Area_Tensor > 0:
        Linhas.append(f"Tensores: {MATERIAIS[D.Material_Tensor].Name}, area {D.Area_Tensor*1e6:.2f} mm^2 cada")
    else:
        Linhas.append("Tensores: nenhum")
    Linhas.append(f"F = 0.6*Massa + 0.004*Custo = {D.F():.4f}")
    Linhas.append(f"F.S minimo: {Resultado.Fator_Minimo:.4f} ({Resultado.Modo_Critico}, {Resultado.Laminado_Critico}), requerido {Main.FS}")
    Linhas.append(f"Torcao na ponta: {Resultado.Theta_Z:.4f} graus, Deflecao: {Resultado.Theta_X:.4f} graus, {Resultado.Delta_Y:.5f} m")
    Linhas.append(f"Margens [resistencia, torcao, deflexao] (admissivel <= 0): {np.round(Resultado.Margens(), 4).tolist()}")
    return "\n".join(Linhas)


def Plotar(D, Caminho=None):
    """Campo do indice de falha do design na malha completa (Plotting_Lib). Sem Caminho abre a janela."""
    Analise_Estrutural.NUMERO_DE_PONTOS = Configuration.NUMERO_DE_PONTOS
    Plotting_Lib.Limpar()
    Main.Plotting = True
    try:
        Resultado = D.Avaliar()
    finally:
        Main.Plotting = False
    Plotting_Lib.Plot(Caminho, Titulo=f"F = {D.F():.4f}, F.S minimo {Resultado.Fator_Minimo:.3f} ({Resultado.Modo_Critico}, {Resultado.Laminado_Critico})")


if __name__ == "__main__":
    Parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Parser.add_argument("--max-pares", type=int, default=12, help="maximo de pares +-theta por laminado de pele")
    Parser.add_argument("--sem-camada-unica", action="store_true", help="so pares +-theta (sem a camada unica a 0/90 graus)")
    Parser.add_argument("--folga-torcao", type=float, default=0.25, help="corte heuristico da torcao (ver acima)")
    Parser.add_argument("--incumbente", type=float, default=np.inf, help="F de um design admissivel conhecido, para cortar mais cedo")
    Parser.add_argument("--pontos", type=int, default=50, help=f"pontos por segmento durante a procura (verificacao final com {Configuration.NUMERO_DE_PONTOS})")
    Parser.add_argument("--processos", type=int, default=cpu_count())
    Parser.add_argument("--inicio", type=int, default=0, help="retomar a partir deste dimensionamento (os anteriores ja foram vistos)")
    Parser.add_argument("--plotar", metavar="JSON", help="so mostrar o campo do indice de falha de um resultado guardado")
    Args = Parser.parse_args()

    if Args.plotar:
        with open(Args.plotar, encoding="utf-8") as Ficheiro:
            D = Design(**json.load(Ficheiro))
        Analise_Estrutural.NUMERO_DE_PONTOS = Configuration.NUMERO_DE_PONTOS
        print(Descrever(D))
        Plotar(D)
        raise SystemExit

    Inicio = time.perf_counter()
    Peles_1, Unicas_1, Peles_2, Unicas_2, F_Peles = Enumerar_Peles(Args.max_pares, not Args.sem_camada_unica)
    F_Incumbente, Melhor = Args.incumbente, None
    Contagem = {"Corte_Deflexao": 0, "Corte_Torcao": 0, "Inadmissivel": 0, "Admissivel": 0}
    Avaliacoes, Proximo = 0, Args.inicio
    Lote = 4*Args.processos
    print(f"{len(F_Peles)} dimensionamentos da pele enumerados")
    with Pool(Args.processos) as Pool_Processos:
        while Proximo < len(F_Peles) and F_Peles[Proximo] < F_Incumbente:
            #Lote seguinte em ordem de F; todos com F da pele abaixo do incumbente atual
            Fim = Proximo
            while Fim < len(F_Peles) and Fim - Proximo < Lote and F_Peles[Fim] < F_Incumbente:
                Fim += 1
            Trabalhos = [(Peles_1[k].tolist(), Peles_2[k].tolist(), int(Unicas_1[k]), int(Unicas_2[k]), F_Peles[k], F_Incumbente,
                          Args.folga_torcao, Args.pontos, k)
                         for k in range(Proximo, Fim)]
            for Resposta in Pool_Processos.imap(Avaliar_Candidato, Trabalhos):
                Contagem[Resposta["Estado"]] += 1
                Avaliacoes += Resposta["Avaliacoes"]
                if Resposta["Estado"] == "Admissivel" and Resposta["F"] < F_Incumbente:
                    Verificado = Verificar(Resposta["Design"])
                    if Verificado is not None and Verificado.F() < F_Incumbente:
                        Melhor, F_Incumbente = Verificado, Verificado.F()
                        print(f"  novo melhor F = {F_Incumbente:.4f}: pele {Melhor.Pele.Descrever()}, "
                              f"tensor {MATERIAIS[Melhor.Material_Tensor].Name} {Melhor.Area_Tensor*1e6:.2f} mm^2", flush=True)
            Proximo = Fim
            print(f"  {Proximo} dimensionamentos vistos, F da pele ate {F_Peles[Proximo-1]:.3f}, {Contagem}, {Avaliacoes} analises, {time.perf_counter()-Inicio:.0f} s", flush=True)

    print(f"\nTempo: {time.perf_counter()-Inicio:.1f} s, analises: {Avaliacoes}")
    if Melhor is None:
        print("Nenhum design admissivel encontrado (aumentar --max-pares?)")
    else:
        Analise_Estrutural.NUMERO_DE_PONTOS = Configuration.NUMERO_DE_PONTOS
        Texto = Descrever(Melhor)
        print(Texto)
        os.makedirs(PASTA_RESULTADOS, exist_ok=True)
        Caminho = os.path.join(PASTA_RESULTADOS, "Otimizacao_Decomposta")
        with open(Caminho + ".txt", "w", encoding="utf-8") as Ficheiro:
            Ficheiro.write(Texto + "\n")
        with open(Caminho + ".json", "w", encoding="utf-8") as Ficheiro:
            json.dump(Melhor.Para_Dict(), Ficheiro, indent=2)
        Plotar(Melhor, Caminho + ".png")
        print(f"\nGuardado em {Caminho}.txt/.json/.png")
