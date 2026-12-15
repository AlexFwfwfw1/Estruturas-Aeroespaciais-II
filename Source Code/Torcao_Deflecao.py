import numpy as np
from scipy import integrate

def Integral_Acumulada(f, dx):
    """Integral de f desde o primeiro ponto ate cada ponto. Em cada intervalo integra a parabola pelos 3 pontos vizinhos."""
    Intervalos = np.empty(len(f)-1)
    Intervalos[:-1] = dx/12*(5*f[:-2] + 8*f[1:-1] - f[2:])
    Intervalos[-1] = dx/12*(-f[-3] + 8*f[-2] + 5*f[-1])
    return np.concatenate(([0.0], np.cumsum(Intervalos)))

def _Integrar(f, dx):
    n = len(f)
    if n >= 3 and ((n - 1) & (n - 2)) == 0:
        return integrate.romb(f, dx=dx, show=False)
    return integrate.simpson(f, dx=dx)

def Deformacao_E_Torcao(Torcao, Deflecao, Paco_Z):
    Torcao, Deflecao = np.flip(np.array(Torcao)), np.flip(np.array(Deflecao))
    Torcao_Ponta = _Integrar(Torcao, Paco_Z)
    Deflecao_Ponta = _Integrar(Deflecao, Paco_Z)
    Deflecao_Int_Temp = Integral_Acumulada(Deflecao, Paco_Z)
    Deflecao_Int_Metro = _Integrar(Deflecao_Int_Temp, Paco_Z)
    
    Torcao_Ponta = np.rad2deg(Torcao_Ponta)
    Deflecao_Ponta = np.rad2deg(np.arctan(Deflecao_Ponta))
    return Torcao_Ponta, Deflecao_Ponta, Deflecao_Int_Metro
