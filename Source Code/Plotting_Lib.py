from mpl_toolkits.mplot3d import Axes3D
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import numpy as np

PONTOFS = []
Ponto_X_Plot = []
Ponto_Y_Plot = []
Ponto_Z_Plot = []
A = 1

def Adiocionar_Ponto(ponto):
    PONTOFS.append(ponto)
    
def Adicionar_Coor(X,Y,Z):
    
    global Ponto_X_Plot
    global Ponto_Y_Plot
    global Ponto_Z_Plot
    
    Ponto_X_Plot.append(X)
    Ponto_Y_Plot.append(Y)
    Ponto_Z_Plot.append(Z)

def Limpar():
    PONTOFS.clear()
    Ponto_X_Plot.clear()
    Ponto_Y_Plot.clear()
    Ponto_Z_Plot.clear()

def Adicionar_Pontos(X, Y, Z, Indice_Falha):
    #Versao vetorizada: X, Y, Z (ou um Z escalar) e Indice_Falha sao arrays
    Ponto_X_Plot.extend(X)
    Ponto_Y_Plot.extend(Y)
    Ponto_Z_Plot.extend(np.broadcast_to(Z, np.shape(X)))
    PONTOFS.extend(Indice_Falha)

def Plot(Caminho=None, Titulo=None):
    """Campo do indice de falha (1/lambda) na fuselagem. Com Caminho guarda a figura em vez de a mostrar."""
    if not PONTOFS:
        return

    Z, X, Y, Indice = (np.array(Lista) for Lista in (Ponto_Z_Plot, Ponto_X_Plot, Ponto_Y_Plot, PONTOFS))
    fig = plt.figure(figsize=(11, 6))
    ax = fig.add_subplot(111, projection='3d')
    # ax.set_proj_type('persp', focal_length=0.2)
    img = ax.scatter(Z, X, Y, c=Indice, cmap="jet", s=2)
    #Proporcoes reais da fuselagem
    ax.set_box_aspect((np.ptp(Z), np.ptp(X), np.ptp(Y)))
    ax.view_init(elev=22, azim=-55)
    ax.yaxis.set_major_locator(MaxNLocator(3))
    ax.zaxis.set_major_locator(MaxNLocator(3))
    ax.set_xlabel("z [m]")
    ax.set_ylabel("x [m]", labelpad=8)
    ax.set_zlabel("y [m]", labelpad=4)
    if Titulo:
        ax.set_title(Titulo)
    fig.colorbar(img, shrink=0.6, pad=0.12, label="Indice de falha 1/lambda (falha se >= 1/F.S)")
    if Caminho:
        fig.savefig(Caminho, dpi=150, bbox_inches="tight")
        plt.close(fig)
    else:
        plt.show()
