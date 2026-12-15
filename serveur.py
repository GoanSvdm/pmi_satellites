#Serveur python renvoie réponse modèle NRLMSIS

from datetime import datetime, timedelta, timezone
import numpy as np
import pymsis
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from getKpindex import getKpindex
import time

app = FastAPI()

# Autorise ton HTML à appeler le serveur (nécessaire car origines différentes)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],      # OK pour la démo, on restreindra en production
    allow_methods=["GET"],
    allow_headers=["*"],
)

@app.get("/densite")
def densite(lat: float, lon: float, alt: float, date: str):
    """
    date au format ISO UTC : 2026-11-03T20:00
    alt en km, lat/lon en degrés
    """
    try:
        d = np.array([date], dtype="datetime64[m]")
    except ValueError:
        raise HTTPException(status_code=400, detail="Format de date invalide")

    if not (0 <= alt <= 1000):
        raise HTTPException(status_code=400, detail="Altitude hors plage (0-1000 km)")

    resultat = pymsis.calculate(d, lon, lat, alt)
    rho = float(resultat[0, pymsis.Variable.MASS_DENSITY])

    resultat_calme = pymsis.calculate(d, lon, lat, alt,
        f107s=[70], f107as=[70], aps=[[4]*7],
        geomagnetic_activity=-1,)
    rho_calme = float(resultat_calme[0, pymsis.Variable.MASS_DENSITY])

    return {"densite_kg_m3": rho, "densite_calme": rho_calme, "alt_km": alt, "date": date}

@app.get("/hp30")
def hp30(heures: int = 120):
    if not (1 <= heures <= 240):
        raise HTTPException(status_code=400, detail="heures doit être entre 1 et 240")

    fin = datetime.now(timezone.utc)
    debut = fin - timedelta(hours=heures)
    fmt = "%Y-%m-%dT%H:%M:%SZ"

    try:
        temps, valeurs, _ = getKpindex(debut.strftime(fmt), fin.strftime(fmt), "Hp30")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"GFZ injoignable : {e}")

    if not temps:
        raise HTTPException(status_code=502, detail="Aucune donnée reçue du GFZ")

    return {"datetime": list(temps), "Hp30": list(valeurs)}


_cache_grille = {}   # clé -> (timestamp, résultat)
DUREE_CACHE = 600    # 10 minutes

@app.get("/grille")
def grille(alt: float, pas: int = 10, date: str | None = None):
    """
    Densité NRLMSIS sur une grille lat/lon à l'altitude alt (km).
    Renvoie un tableau [nb_lat][nb_lon], lat de -90 à 90, lon de -180 à 180.
    """
    if not (150 <= alt <= 1000):
        raise HTTPException(status_code=400, detail="Altitude hors plage (150-1000 km)")
    if pas not in (5, 10, 15, 20):
        raise HTTPException(status_code=400, detail="pas doit valoir 5, 10, 15 ou 20")

    if date is None:
        maintenant = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        # arrondi à 10 min pour que le cache serve plusieurs visiteurs
        maintenant = maintenant.replace(minute=(maintenant.minute // 10) * 10)
        date = maintenant.strftime("%Y-%m-%dT%H:%M")

    try:
        d = np.array([date], dtype="datetime64[m]")
    except ValueError:
        raise HTTPException(status_code=400, detail="Format de date invalide")

    cle = (round(alt), pas, date)
    now = time.time()
    if cle in _cache_grille and now - _cache_grille[cle][0] < DUREE_CACHE:
        return _cache_grille[cle][1]

    lats = np.arange(-90, 90 + pas, pas)
    lons = np.arange(-180, 180 + pas, pas)

    # pymsis.calculate(dates, lons, lats, alts) -> forme (dates, lons, lats, alts, variables)
    res = pymsis.calculate(d, lons, lats, [alt])
    rho = res[0, :, :, 0, pymsis.Variable.MASS_DENSITY]   # (lons, lats)
    rho = np.nan_to_num(rho.T, nan=0.0)                    # -> (lats, lons)

    sortie = {
        "alt_km": alt,
        "date": date,
        "pas": pas,
        "lats": lats.tolist(),
        "lons": lons.tolist(),
        "densite_kg_m3": rho.tolist(),
    }
    _cache_grille[cle] = (now, sortie)

    # nettoyage simple du cache
    for k in [k for k, v in _cache_grille.items() if now - v[0] > 3 * DUREE_CACHE]:
        del _cache_grille[k]

    return sortie
