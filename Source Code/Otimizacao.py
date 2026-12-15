"""Otimizacao do laminado com um algoritmo genetico de variaveis mistas (pymoo).

Cada laminado de pele (1: paredes e semicirculo, 2: viga horizontal) e descrito por N_GRUPOS grupos
balanceados +-theta, cada um com angulo (continuo, ou discreto com --passo-angulo), material e numero de pares.
Os tensores (laminado 3) tem camadas a 0 graus de cada material, e uma largura continua.

As restricoes sao as margens de Main.Resultado (resistencia com F.S, torcao e deflexao), admissivel quando <= 0.
A selecao poe sempre as solucoes admissiveis a frente, e entre estas minimiza 0.6*Massa + 0.004*Custo.

A procura usa uma malha de --pontos pontos por segmento de parede (por defeito 50, erro ~0.2% na margem de
resistencia) e o melhor design e verificado no fim com Configuration.NUMERO_DE_PONTOS.

Uso:
    python Otimizacao.py                        #angulos livres
    python Otimizacao.py --passo-angulo 45      #apenas 0, +-45 e 90
    python Otimizacao.py --populacao 150 --geracoes 400 --seed 1
"""
import argparse
import json
import os
from multiprocessing import Pool, cpu_count

import numpy as np
from pymoo.core.mixed import MixedVariableGA
from pymoo.core.problem import ElementwiseProblem
from pymoo.core.variable import Choice, Integer, Real
from pymoo.optimize import minimize
from pymoo.termination.default import DefaultSingleObjectiveTermination
try:
    from pymoo.parallelization.starmap import StarmapParallelization
except ImportError: #pymoo <= 0.6.1
    from pymoo.core.problem import StarmapParallelization

import Analise_Estrutural
import Configuration
import Main
import Materiais
import Massa_E_Custo
from Definicao_Laminado import Laminado_Class, Grupos_Balanceados

#Sem plots durante a otimizacao (Main.Avaliar_Laminados guardaria todos os pontos em memoria)
Main.Plotting = False

N_GRUPOS = 3            #grupos +-theta por laminado de pele
MAX_PARES = 20          #pares +-theta por grupo (ate 2*MAX_PARES camadas)
MAX_CAMADAS_TENSOR = 40 #camadas a 0 graus de cada material nos tensores
LARGURA_TENSOR_MAX = 0.2
F_INADMISSIVEL = 1e9    #laminado vazio
MATERIAIS = Materiais.Materials_List
PASTA_RESULTADOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Results")


def Descodificar(X, Passo_Angulo):
    """Variaveis do pymoo -> (Grupos do laminado 1, 2 e 3, largura do tensor, camadas por material de cada laminado)."""
    Grupos, Camadas_Por_Material = [], []
    for Lam in (1, 2):
        Grupos_Lam, Camadas_Lam = [], np.zeros(len(MATERIAIS))
        for g in range(N_GRUPOS):
            Angulo = float(X[f"ang_{Lam}_{g}"])
            if Passo_Angulo:
                Angulo = Angulo*Passo_Angulo
            Material, N_Pares = int(X[f"mat_{Lam}_{g}"]), int(X[f"n_{Lam}_{g}"])
            if N_Pares == 0:
                continue
            Grupos_Lam += Grupos_Balanceados(Angulo, MATERIAIS[Material], N_Pares)
            Camadas_Lam[Material] += 2*N_Pares
        Grupos.append(Grupos_Lam)
        Camadas_Por_Material.append(Camadas_Lam)
    Largura_Tensor = float(X["largura_tensor"])
    Camadas_Tensor = np.array([int(X[f"n_3_{m}"]) for m in range(len(MATERIAIS))])
    Grupos_Tensor = [(0.0, MATERIAIS[m], Camadas_Tensor[m]) for m in range(len(MATERIAIS)) if Camadas_Tensor[m] > 0]
    if not Grupos_Tensor or Largura_Tensor == 0.0:
        #Sem tensores: camada ficticia com largura zero para manter Laminado_3 valido e A3 = 0
        Grupos_Tensor = [(0.0, MATERIAIS[0], 1)]
        Largura_Tensor = 0.0
        Camadas_Tensor = np.zeros(len(MATERIAIS), dtype=int)
    Grupos.append(Grupos_Tensor)
    Camadas_Por_Material.append(Camadas_Tensor)
    return Grupos, Largura_Tensor, Camadas_Por_Material


def Avaliar_Design(X, Passo_Angulo):
    """Devolve (F, Margens, Resultado). Resultado e None se algum laminado esta vazio."""
    Grupos, Largura_Tensor, Camadas_Por_Material = Descodificar(X, Passo_Angulo)
    Laminados = tuple(Laminado_Class.De_Grupos(Grupos_Lam, Nome) for Grupos_Lam, Nome in zip(Grupos, Main.LAMINADOS_NOMES))
    Resultado = Main.Avaliar_Laminados(Laminados, Largura_Tensor)
    if Resultado is None:
        return F_INADMISSIVEL, np.ones(3), None
    F = Massa_E_Custo.Funcao_Minimo_Por_Material(*Camadas_Por_Material, Largura_Tensor)
    return F, Resultado.Margens(), Resultado


class Problema_Laminado(ElementwiseProblem):
    def __init__(self, Passo_Angulo=None, Pontos=Configuration.NUMERO_DE_PONTOS, **kwargs):
        self.Passo_Angulo = Passo_Angulo
        self.Pontos = Pontos
        Variaveis = {}
        for Lam in (1, 2):
            for g in range(N_GRUPOS):
                if Passo_Angulo:
                    Variaveis[f"ang_{Lam}_{g}"] = Integer(bounds=(0, int(90//Passo_Angulo)))
                else:
                    Variaveis[f"ang_{Lam}_{g}"] = Real(bounds=(0.0, 90.0))
                Variaveis[f"mat_{Lam}_{g}"] = Choice(options=list(range(len(MATERIAIS))))
                Variaveis[f"n_{Lam}_{g}"] = Integer(bounds=(0, MAX_PARES))
        for m in range(len(MATERIAIS)):
            Variaveis[f"n_3_{m}"] = Integer(bounds=(0, MAX_CAMADAS_TENSOR))
        Variaveis["largura_tensor"] = Real(bounds=(0.0, LARGURA_TENSOR_MAX))
        super().__init__(vars=Variaveis, n_obj=1, n_ieq_constr=3, **kwargs)

    def _evaluate(self, X, out, *args, **kwargs):
        #Malha mais grosseira durante a procura (definido aqui para valer tambem nos processos filhos)
        Analise_Estrutural.NUMERO_DE_PONTOS = self.Pontos
        F, Margens, _ = Avaliar_Design(X, self.Passo_Angulo)
        out["F"] = F
        out["G"] = Margens


def Descrever(X, Passo_Angulo):
    Grupos, Largura_Tensor, _ = Descodificar(X, Passo_Angulo)
    F, Margens, Resultado = Avaliar_Design(X, Passo_Angulo)
    Linhas = []
    for Nome, Grupos_Lam in zip(Main.LAMINADOS_NOMES, Grupos):
        if Nome == "Laminado_3" and Largura_Tensor == 0.0:
            Linhas.append("Laminado_3: nenhum (sem tensores)")
            continue
        Linhas.append(f"{Nome}: {sum(n for _, _, n in Grupos_Lam)} camadas")
        for Angulo, Material, N in Grupos_Lam:
            Linhas.append(f"    {Angulo:+7.2f} graus  {Material.Name:5s} x {N}")
    Linhas.append(f"Largura do tensor: {Largura_Tensor:.5f} m")
    Linhas.append(f"F = 0.6*Massa + 0.004*Custo = {F:.4f}")
    if Resultado is not None:
        Linhas.append(f"F.S minimo: {Resultado.Fator_Minimo:.4f} ({Resultado.Modo_Critico}, {Resultado.Laminado_Critico}), requerido {Main.FS}")
        Linhas.append(f"Torcao na ponta: {Resultado.Theta_Z:.4f} graus, Deflecao: {Resultado.Theta_X:.4f} graus, {Resultado.Delta_Y:.5f} m")
    Linhas.append(f"Margens [resistencia, torcao, deflexao] (admissivel <= 0): {np.round(Margens, 4).tolist()}")
    return "\n".join(Linhas), Margens


if __name__ == "__main__":
    Parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Parser.add_argument("--passo-angulo", type=float, default=None, help="angulos discretos em multiplos deste passo (graus); omitir para angulos livres")
    Parser.add_argument("--populacao", type=int, default=100)
    Parser.add_argument("--geracoes", type=int, default=300, help="maximo de geracoes (para mais cedo se estagnar)")
    Parser.add_argument("--pontos", type=int, default=50, help=f"pontos por segmento de parede durante a procura (o design final e verificado com {Configuration.NUMERO_DE_PONTOS})")
    Parser.add_argument("--seed", type=int, default=None)
    Parser.add_argument("--processos", type=int, default=cpu_count())
    Args = Parser.parse_args()

    with Pool(Args.processos) as Pool_Processos:
        Problema = Problema_Laminado(Args.passo_angulo, Args.pontos, elementwise_runner=StarmapParallelization(Pool_Processos.starmap))
        Algoritmo = MixedVariableGA(pop_size=Args.populacao)
        Terminacao = DefaultSingleObjectiveTermination(ftol=1e-6, period=50, n_max_gen=Args.geracoes)
        Resultado_Otimizacao = minimize(Problema, Algoritmo, Terminacao, seed=Args.seed, verbose=True)

    Melhor = Resultado_Otimizacao.X
    if Melhor is None:
        #Nenhuma solucao admissivel: mostrar a menos inadmissivel
        Melhor = min(Resultado_Otimizacao.pop, key=lambda Individuo: (Individuo.CV[0], Individuo.F[0])).X
        print("\nNenhum design admissivel encontrado. O menos inadmissivel:")
    #Verificacao final com a malha completa
    Analise_Estrutural.NUMERO_DE_PONTOS = Configuration.NUMERO_DE_PONTOS
    Texto, Margens_Finais = Descrever(Melhor, Args.passo_angulo)
    if np.any(Margens_Finais > 0):
        Texto += f"\nAVISO: inadmissivel com {Configuration.NUMERO_DE_PONTOS} pontos por segmento. Repetir com --pontos maior."
    print(f"\nTempo: {Resultado_Otimizacao.exec_time:.1f} s, avaliacoes: {Resultado_Otimizacao.algorithm.evaluator.n_eval}\n")
    print(Texto)

    os.makedirs(PASTA_RESULTADOS, exist_ok=True)
    Sufixo = f"passo{Args.passo_angulo:g}" if Args.passo_angulo else "livre"
    Caminho = os.path.join(PASTA_RESULTADOS, f"Otimizacao_{Sufixo}_seed{Args.seed}")
    with open(Caminho + ".txt", "w", encoding="utf-8") as Ficheiro:
        Ficheiro.write(Texto + "\n")
    with open(Caminho + ".json", "w", encoding="utf-8") as Ficheiro:
        json.dump({k: (v.item() if hasattr(v, "item") else v) for k, v in Melhor.items()}, Ficheiro, indent=2)
    print(f"\nGuardado em {Caminho}.txt/.json")
