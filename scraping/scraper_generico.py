"""Scraping genérico con tu Chrome abierto con depuración remota (puerto 9222). Sirve para cualquier página.

    chrome.exe --remote-debugging-port=9222 --user-data-dir='D:\\Nahum\\.scraper_chrome'   (perfil en Windows, no en WSL)
    .venv/bin/python scraping/scraper_generico.py extraer URL "h2 a" [--atributo href] [--salida datos.csv]
    .venv/bin/python scraping/scraper_generico.py audio URL [--descargar carpeta]

`extraer` imprime (o guarda en CSV) el texto, o el atributo, de los elementos que casan con el selector CSS.
`audio` lista los enlaces DIRECTOS a archivos de audio de la página (<audio>, <source>, <a href="x.mp3">).
Con --descargar los baja: úsalo solo con audio que tengas derecho a descargar. No sigue streams HLS, blobs
ni URLs firmadas: si la página no sirve un archivo directo, no hay nada que bajar.
Respeta robots.txt y espera entre peticiones.
Desde WSL el puerto 9222 de Windows no es alcanzable: el script se relanza solo con uvx.exe (Python de Windows).
"""
import argparse
import csv
import subprocess
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib import request, robotparser
from urllib.parse import urljoin, urlparse

AGENTE = "scraper-practica"
CDP = "http://localhost:9222"
PAUSA = 2  # s entre peticiones
EXTENSIONES_AUDIO = (".mp3", ".ogg", ".oga", ".wav", ".flac", ".m4a", ".opus")


def permitido(url):
    p = urlparse(url)
    rp = robotparser.RobotFileParser(f"{p.scheme}://{p.netloc}/robots.txt")
    rp.read()  # un 404 cuenta como "todo permitido"; un fallo de red lanza OSError y para el script
    return rp.can_fetch(AGENTE, url)


class _Enlaces(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag in ("a", "audio", "source"):
            a = dict(attrs)
            if u := a.get("href") or a.get("src"):
                self.urls.append(u)


def enlaces_audio(html, base):
    """URLs absolutas de archivos de audio directos; ignora la query al mirar la extensión."""
    p = _Enlaces()
    p.feed(html)
    return sorted({urljoin(base, u) for u in p.urls if urlparse(u).path.lower().endswith(EXTENSIONES_AUDIO)})


def descargar(url, carpeta):
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / Path(urlparse(url).path).name
    req = request.Request(url, headers={"User-Agent": AGENTE})
    with request.urlopen(req, timeout=30) as r:
        if not r.headers.get_content_type().startswith(("audio/", "application/ogg")):
            raise ValueError(f"{url} no devuelve audio ({r.headers.get_content_type()})")
        destino.write_bytes(r.read())
    return destino


def _wpath(p):
    return subprocess.check_output(["wslpath", "-w", str(Path(p).resolve())], text=True).strip()


def relanzar_en_windows():
    args = sys.argv[1:]
    for i in range(1, len(args)):
        if args[i - 1] in ("--salida", "--descargar"):
            args[i] = _wpath(args[i])
    cmd = ["uvx.exe", "--python", "3.12", "--with", "playwright", "python", _wpath(__file__), *args]
    sys.exit(subprocess.run(cmd, cwd="/mnt/c").returncode)  # cwd en C: porque Windows no admite una ruta WSL


def main():
    if sys.platform == "linux":
        relanzar_en_windows()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="modo", required=True)
    e = sub.add_parser("extraer")
    e.add_argument("url")
    e.add_argument("selector")
    e.add_argument("--atributo")
    e.add_argument("--salida", type=Path)
    a = sub.add_parser("audio")
    a.add_argument("url")
    a.add_argument("--descargar", type=Path)
    args = ap.parse_args()

    if not permitido(args.url):
        sys.exit("robots.txt no permite esta URL")

    from playwright.sync_api import sync_playwright  # aquí para poder probar el resto sin Playwright

    with sync_playwright() as p:
        try:
            navegador = p.chromium.connect_over_cdp(CDP)
        except Exception as err:
            sys.exit(f"No hay Chrome escuchando en {CDP}; ábrelo con --remote-debugging-port=9222 ({err})")
        pagina = navegador.contexts[0].new_page()
        try:
            pagina.goto(args.url, wait_until="domcontentloaded")
            if args.modo == "extraer":
                valores = pagina.eval_on_selector_all(
                    args.selector, "(els, a) => els.map(e => a ? e.getAttribute(a) : e.textContent.trim())", args.atributo)
            else:
                valores = enlaces_audio(pagina.content(), pagina.url)
        finally:
            pagina.close()  # no navegador.close(): cerraría tu Chrome

    if args.modo == "extraer" and args.salida:
        with args.salida.open("w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([v] for v in valores)
    else:
        print("\n".join(map(str, valores)) or "No se encontró nada")
    if args.modo == "audio" and args.descargar:
        for u in valores:
            time.sleep(PAUSA)
            print("guardado:", descargar(u, args.descargar))


if __name__ == "__main__":
    main()
