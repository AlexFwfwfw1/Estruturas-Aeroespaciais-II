from Constantes import *
from Materiais import *
import Teste_de_falha
import math

import numpy as np


class Laminado_Class:
    def __init__(self,Matriz_Laminado, Matriz_K_Possibilities, Matriz_Theta_Possibilidades, Name):
        #Matriz_Laminado: numero de camadas por (indice do angulo, indice do material)
        self.Matriz_Laminado = Matriz_Laminado
        Camadas = []
        Shape_Lam = np.shape(Matriz_Laminado)
        for i in range(Shape_Lam[0]):
            for j in range(Shape_Lam[1]):
                if Matriz_Laminado[i,j] == 0:
                    continue
                Camadas.append((Matriz_K_Possibilities[i,j], Matriz_Theta_Possibilidades[i,j], Materials_List[j], Matriz_Laminado[i,j]))
        self.Construir(Camadas, Name)

    @classmethod
    def De_Grupos(cls, Grupos, Name):
        """Laminado a partir de grupos (Angulo em graus, Material, Numero de camadas), com qualquer angulo."""
        Camadas = []
        for Angulo, Material, N_Camadas in Grupos:
            if N_Camadas == 0:
                continue
            Matriz_K_Camada, Matriz_Theta = Obter_Matriz_K_Barra(Material, Angulo)
            Camadas.append((np.asarray(Matriz_K_Camada), np.asarray(Matriz_Theta), Material, N_Camadas))
        Laminado = cls.__new__(cls)
        Laminado.Construir(Camadas, Name)
        return Laminado

    def Construir(self, Camadas, Name):
        #Camadas: lista de (Matriz K barra, Matriz Theta, Material, Numero de camadas), sem grupos vazios
        self.Name = Name
        self.Cancelar = len(Camadas) == 0
        if self.Cancelar:
            return
        self.Obter_Laminado(Camadas)
        self.Propriadades()
        self.rho_Laminado(Camadas)
        
    def Propriadades(self):
        self.Ex = 1/(self.Espessura_Total*self.Matriz_A_Inversa[0,0])
        self.Ey = 1/(self.Espessura_Total*self.Matriz_A_Inversa[1,1])
        self.Gxy = 1/(self.Espessura_Total*self.Matriz_A_Inversa[2,2])
        self.Vxy = -self.Matriz_A_Inversa[0,1]/self.Matriz_A_Inversa[0,0]
        self.Vyx = -self.Matriz_A_Inversa[0,1]/self.Matriz_A_Inversa[1,1]
        self.Mx = -self.Matriz_A_Inversa[0,2]/self.Matriz_A_Inversa[0,0]
        self.My = -self.Matriz_A_Inversa[1,2]/self.Matriz_A_Inversa[1,1]

    def rho_Laminado(self, Camadas):
        self.rho_Medio = sum(N_Camadas*Material.rho for _, _, Material, N_Camadas in Camadas)/self.Num_Camadas

    def Escrever_Propriadades(self):
        print(f"Ex : {self.Ex}\nEy : {self.Ey}\nGxy : {self.Gxy}\nvxy : {self.Vxy}\nvyx : {self.Vyx}\nmx : {self.Mx}\nmy : {self.My}\nt_total : {self.Espessura_Total}")
        
    def Obter_Laminado(self, Camadas):

        Espessura_Camada = ESPESSURA_CAMADA
        self.Num_Camadas = sum(N_Camadas for _, _, _, N_Camadas in Camadas)
        
        self.Espessura_Total = Espessura_Camada*self.Num_Camadas
        self.Matriz_A = np.zeros((3,3))
        for Matriz_K, _, _, N_Camadas in Camadas:
            self.Matriz_A += Matriz_K * N_Camadas
        self.Matriz_A = Espessura_Camada * self.Matriz_A
        
        self.Matriz_A_Inversa = np.linalg.inv(self.Matriz_A)

        self.List_Matriz_Stress = []
        for Matriz_K, Matriz_Theta, Material, _ in Camadas:
            self.List_Matriz_Stress.append((self.Espessura_Total * Matriz_Theta @ Matriz_K @ self.Matriz_A_Inversa, Material))

        #Versao vetorizada para o Teste_de_falha: (Camadas,3,3) e resistencias com forma (Camadas,1)
        self.Matrizes_Stress = np.array([Matriz for Matriz, _ in self.List_Matriz_Stress])
        Materiais_Camadas = [Material for _, Material in self.List_Matriz_Stress]
        self.Resistencias = tuple(np.array([[getattr(Material, Nome)] for Material in Materiais_Camadas]) for Nome in ("Xt", "Xc", "Yt", "Yc", "S"))
        self.Coeficientes_Camadas = Teste_de_falha.Coeficientes_Camadas(self)
                

def Grupos_Balanceados(Angulo, Material, N_Pares):
    """Um grupo +-theta. A 0 e 90 graus +theta e -theta sao iguais, logo e um so grupo com 2*N_Pares camadas."""
    if Angulo % 90 == 0:
        return [(Angulo, Material, 2*N_Pares)]
    return [(Angulo, Material, N_Pares), (-Angulo, Material, N_Pares)]


def Obter_Matriz_K_Barra(Material, angulo):
    
    angulo = math.radians(angulo)
    
    m = np.cos(angulo)
    n = np.sin(angulo)
    
    K11 = Material.E1/(1-Material.v12*Material.v21)
    K22 = Material.E2/(1-Material.v12*Material.v21)
    K12 = K11*Material.v21
    K33 = Material.G12
    
    Vetor_K = np.array([K11,K22,K12,K33])
    Matriz_K = np.array([
        [K11, K12, 0],
        [K12, K22, 0],
        [0, 0, K33]
    ])
    
    Matriz_Rotacao = np.array([
        [m**2, n**2, m*n],
        [n**2, m**2, -m*n],
        [-2*m*n, 2*m*n, m**2-n**2]
    ])
    
    Matriz_Rotacao_Inversa = np.array([
        [m**2, n**2, -2*m*n],
        [n**2, m**2, 2*m*n],
        [m*n, -m*n, m**2-n**2]
    ])
    
    Matriz_Theta = np.array([
                [m**2, n**2, 2*n*m],
                [n**2, m**2, -2*n*m],
                [-n*m, n*m , m**2-n**2]
                ]) 
    
    #Matriz_Theta será necessaria nos calculos para o stress.
    
    Matriz_K_Barra = Matriz_Rotacao_Inversa @ Matriz_K @ Matriz_Rotacao
    
    return Matriz_K_Barra,Matriz_Theta
    
    
def Obter_Matriz_K_Possibilities(Possible_Angles, Possible_Materials):

    Matriz_K_Possibilities = np.zeros((len(Possible_Angles),len(Possible_Materials), 3, 3))
    Matriz_Theta_Possibilidades = np.zeros((len(Possible_Angles),len(Possible_Materials), 3, 3))
    
    for Angle in range(0,len(Possible_Angles)):
        for Material in range(0,len(Possible_Materials)):
            Matriz_K_Camada,Matriz_Theta = Obter_Matriz_K_Barra(Possible_Materials[Material], Possible_Angles[Angle])
            Matriz_K_Possibilities[Angle,Material] = Matriz_K_Camada
            Matriz_Theta_Possibilidades[Angle,Material] = Matriz_Theta
    
    return Matriz_K_Possibilities,Matriz_Theta_Possibilidades

