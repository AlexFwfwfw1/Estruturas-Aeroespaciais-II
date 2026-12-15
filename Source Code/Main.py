from Constantes import *

import Definicao_Laminado
import Propriadades_Seccao
import Carregamento
import Analise_Estrutural
import Afilamento
import Condicoes_Iniciais
import Massa_E_Custo
import Torcao_Deflecao
import Teste_de_falha

import numpy as np
from Configuration import NUMERO_DE_SECCOES, Plotting, Falha, FS
from timeit import default_timer as timer
import Debug

import Plotting_Lib

TORCAO_MAX = 0.5
DEFLECAO_MAX = 0.5

Paco_Z = COMPRIMENTO_FUSELAGEM/(NUMERO_DE_SECCOES-1)
            
LAMINADOS_NOMES = ("Laminado_1", "Laminado_2", "Laminado_3")

class Resultado:
    def __init__(self, Lambdas, Theta_Z, Theta_X, Delta_Y):
        #Lambdas: (3 laminados, N_Criterios), fator de carga minimo ate a falha em toda a fuselagem
        self.Lambdas = Lambdas
        self.Theta_Z = Theta_Z
        self.Theta_X = Theta_X
        self.Delta_Y = Delta_Y
        Laminado, Criterio = np.unravel_index(np.argmin(Lambdas), Lambdas.shape)
        self.Fator_Minimo = Lambdas[Laminado, Criterio]
        self.Modo_Critico = Teste_de_falha.Criterios[Criterio]
        self.Laminado_Critico = LAMINADOS_NOMES[Laminado]

    def Margens(self):
        """Restricoes normalizadas, admissivel quando todas <= 0: [resistencia, torcao, deflexao]."""
        return np.array([
            1 - self.Fator_Minimo/FS if Falha else -np.inf,
            abs(self.Theta_Z)/TORCAO_MAX - 1,
            abs(self.Theta_X)/DEFLECAO_MAX - 1,
        ])

    def Falhou(self):
        return bool(np.any(self.Margens() > 0))

def Avaliar(Laminado1, Laminado2, Laminado3, Espessura_Tensor, Dados_Precomputados):
    """Analisa a fuselagem inteira sem parar na primeira falha. Devolve None se algum laminado esta vazio."""
    Matriz_K_Possbilities, Matriz_Theta_Possibilidades = Dados_Precomputados
    
    #Calcular Matrizes e Propriadades Equivalentes
    Laminado_1 = Definicao_Laminado.Laminado_Class(Laminado1, Matriz_K_Possbilities, Matriz_Theta_Possibilidades, "Laminado_1")
    Laminado_2 = Definicao_Laminado.Laminado_Class(Laminado2, Matriz_K_Possbilities, Matriz_Theta_Possibilidades, "Laminado_2")
    Laminado_3 = Definicao_Laminado.Laminado_Class(Laminado3, Matriz_K_Possbilities, Matriz_Theta_Possibilidades, "Laminado_3")

    return Avaliar_Laminados((Laminado_1, Laminado_2, Laminado_3), Espessura_Tensor)

def Avaliar_Laminados(Laminados, Espessura_Tensor, Testar_Falha=True):
    """Como Avaliar, mas recebe os tres Laminado_Class ja construidos (por exemplo com angulos livres).
    Testar_Falha=False so calcula torcao e deflexao (a margem de resistencia fica -inf), muito mais rapido."""
    if any(Laminado.Cancelar for Laminado in Laminados):
        return None
    Laminado_1, Laminado_2, Laminado_3 = Laminados

    #Todas as seccoes de uma vez, da cauda (z = COMPRIMENTO_FUSELAGEM) ate a raiz (z = 0)
    Seccoes_Z = np.linspace(COMPRIMENTO_FUSELAGEM,0,NUMERO_DE_SECCOES)
    # Propriadades das Seccoes
    Seccao = Propriadades_Seccao.Definir_Propriadades(Seccoes_Z, Laminados, Espessura_Tensor)
    # Carregamento (o segmento [z, z+dz] usa o peso da seccao anterior, mais a ré)
    Forcas, Momentos = Carregamento.Obter_Forcas_e_Momentos(Seccoes_Z, Seccao.Peso_Por_Metro)
    #Forcas de Corte dado o Afilamento
    Forcas_Afilamento, Tensoes_3 = Afilamento.F_Afilamento(Seccao, Momentos, Forcas, Laminado_3, Seccoes_Z)
    #Analise_Estrutural Tensoes Diretas, Corte e Qs0
    Tensoes_1, Tensoes_2, Torcao, Deflecao = Analise_Estrutural.Analise_Total(Seccao, Forcas, Momentos, Laminados, Forcas_Afilamento, Seccoes_Z, Testar_Falha)
    Theta_Z, Theta_X, Delta_Y = Torcao_Deflecao.Deformacao_E_Torcao(Torcao, Deflecao, Paco_Z)

    #Teste de falha: uma chamada vetorizada por laminado para a fuselagem inteira
    if Plotting:
        Plotting_Lib.Limpar()
    Lambdas = np.full((3, Teste_de_falha.N_Criterios), np.inf)
    for i, (Laminado, Tensoes) in enumerate(zip(Laminados, (Tensoes_1, Tensoes_2, Tensoes_3)) if Testar_Falha else ()):
        Tensao_Direta, Tensao_de_Corte, X, Y = (np.ravel(Valor) for Valor in Tensoes)
        if len(Tensao_Direta) == 0:
            continue
        Indices_Pontos = Teste_de_falha.Indices_De_Falha(Tensao_Direta, 0, Tensao_de_Corte, Laminado)
        with np.errstate(divide="ignore"):
            Lambdas[i] = 1/Indices_Pontos.max(axis=1)
        if Plotting:
            Z = np.ravel(np.broadcast_to(Seccoes_Z[:, None], np.shape(Tensoes[0])))
            Plotting_Lib.Adicionar_Pontos(X, Y, Z, Indices_Pontos.max(axis=0))
    return Resultado(Lambdas, Theta_Z, Theta_X, Delta_Y)

def Simulacao(Laminado1, Laminado2, Laminado3, Espessura_Tensor, Dados_Precomputados):
    """Interface antiga: True se falhou (ou, em DEBUG, o ponto critico e os F.S de torcao e deflexao)."""
    Resultado_Analise = Avaliar(Laminado1, Laminado2, Laminado3, Espessura_Tensor, Dados_Precomputados)
    if Resultado_Analise is None:
        return True
    if Plotting:
        Plotting_Lib.Plot()
    if Debug.DEBUG:
        Theta_Z, Theta_X = Resultado_Analise.Theta_Z, Resultado_Analise.Theta_X
        print(f"Torcao: {Theta_Z} graus, Deflecao: {Theta_X} graus, Deflecao_Metro: {Resultado_Analise.Delta_Y} metros")
        Ponto_Critico = (Resultado_Analise.Fator_Minimo, Resultado_Analise.Modo_Critico, Resultado_Analise.Laminado_Critico)
        FS_Torcao = TORCAO_MAX/abs(Theta_Z) if Theta_Z != 0 else np.inf
        FS_Deflecao = DEFLECAO_MAX/abs(Theta_X) if Theta_X != 0 else np.inf
        return Ponto_Critico, FS_Torcao, FS_Deflecao
    return Resultado_Analise.Falhou()
        
    

if __name__ == "__main__":
    Debug.DEBUG = True
    Dados_Precomputados = Condicoes_Iniciais.Matriz_K_Possbilities,Condicoes_Iniciais.Matriz_Theta_Possibilidades

    Espessura_Tensor = Condicoes_Iniciais.Espessura_Tensor
    
    # Obter Laminado
    Laminado_1 = Condicoes_Iniciais.Laminado_Lista_1
    Laminado_2 = Condicoes_Iniciais.Laminado_Lista_2
    Laminado_3 = Condicoes_Iniciais.Laminado_Lista_3

    #F_Min = Massa_E_Custo.Recalcular_Funcao_Minimo(Laminado_1, Laminado_2, Laminado_3, Espessura_Tensor)
    start = timer()
    temp = Simulacao(Laminado_1, Laminado_2, Laminado_3, Espessura_Tensor, Dados_Precomputados)
    F_min = Massa_E_Custo.Recalcular_Funcao_Minimo(Laminado_1, Laminado_2, Laminado_3, Espessura_Tensor)
    if Debug.DEBUG and isinstance(temp, tuple):
        Falha, Torcao, Deflecao = temp
        print(f"Ponto critico: {Falha[1]}, F.S : {Falha[0]} , Laminado: {Falha[2]}")
        print(f"Torcao F.S: {Torcao}, Deflecao F.S : {Deflecao}, F_min: {F_min} ")
    else:
        print(temp)
    end = timer()
    print(f"Time Elapsed: {round((end-start)*1000, 5)} ms")
    #print(F_Min)


#Set Debug constant in Debug.py to True
#Set Plotting constant in Configuration.py to True to create F.S fields plots.