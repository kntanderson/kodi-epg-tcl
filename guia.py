"""Gera o XMLTV para o Kodi com títulos e horários em UTC."""
import datetime as dt
import gzip
import json
import os
import sys
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = 'https://epgshare01.online/epgshare01/epg_ripper_'
FONTES = {
    'https://raw.githubusercontent.com/limaalef/BrazilTVEPG/main/claro.xml': {
        'SONY CHANNEL': ('SonyChannel.br@SD', 'Sony Channel'),
        'AXN': ('AXN.br@SD', 'AXN'),
        'HISTORY': ('History.br@SD', 'History'),
        'RECORD NEWS': ('RecordNews.br@SD', 'Record News'),
        'SBT NEWS HD': ('SBT NEWS HD', 'SBT News'),
        'TV BRASIL': ('TVBrasil.br@SD', 'TV Brasil'),
        'PLAY TV': ('PlayTV.br@SD', 'Play TV'),
        'CANAL UOL': ('CanalUOL.br@SD', 'Canal UOL')},
    BASE+'PLEX1.xml.gz': {
        'plex.tv.Documentary+.plex': ('DocumentaryPlus.us@US', 'Documentary+'),
        'plex.tv.History.Hit.plex': ('HistoryHit.uk@SD', 'History Hit')},
    BASE+'US2.xml.gz': {'Game+.Game.Plus.HD.us2': ('GamePlus.ca@SD', 'Game+')},
    BASE+'UK1.xml.gz': {'GB.News.HD.uk': ('GBNews.uk@SD', 'GB News')},
}
CANAIS = dict(par for mapa in FONTES.values() for par in mapa.values())
MUSICA = {'Totalmusic80s.uk@HD': 'totalmusic80s', 'Totalmusic2000s.uk@HD': 'totalmusic00s'}
CANAIS.update({'CINDIETV.br@HD': 'CINDIE TV', 'Totalmusic80s.uk@HD': 'Totalmusic 80s',
               'Totalmusic2000s.uk@HD': 'Totalmusic 2000s'})
OPCIONAIS = {*MUSICA, 'CINDIETV.br@HD', 'SonyChannel.br@SD', 'History.br@SD', 'AXN.br@SD'}
ERROS = (subprocess.CalledProcessError, OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError)
FORMATO = '%Y%m%d%H%M%S %z'
UTC = dt.timezone.utc
SAIDA = Path('guia.xml')

def ler(arquivo, mapa):
    dados = {cid: {} for cid, _ in mapa.values()}
    for _, item in ET.iterparse(arquivo):
        if item.tag != 'programme':
            continue
        canal = item.get('channel')
        if canal in mapa:
            titulo = (item.findtext('title') or '').strip()
            try:
                inicio, fim = (dt.datetime.strptime(item.get(campo, ''), FORMATO)
                               .astimezone(UTC) for campo in ('start', 'stop'))
            except ValueError:
                continue
            if titulo and inicio < fim:
                dados[mapa[canal][0]][inicio] = (fim, titulo)
        item.clear()
    return dados

def baixar(url, mapa):
    with tempfile.TemporaryFile() as resposta:
        subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location',
                        '--proto', '=https', '--max-time', '75', '--retry', '1', url],
                       check=True, stdout=resposta)
        resposta.seek(0)
        if url.endswith('.gz'):
            with gzip.GzipFile(fileobj=resposta) as xml:
                return ler(xml, mapa)
        return ler(resposta, mapa)

def consultar_json(url):
    resposta = subprocess.run([
        'curl', '--fail', '--silent', '--show-error', '--location',
        '--proto', '=https', '--max-time', '20', '--retry', '1',
        '-H', 'Accept: application/json', '-H', 'X-Plex-Provider-Version: 7.2',
        url
    ], check=True, stdout=subprocess.PIPE)
    return json.loads(resposta.stdout)

def musica(slug):
    dados = consultar_json(
        f'https://api.40mediagroup.com/xmltv/programacion/{slug}/guia.json')
    grade = {}
    for item in dados['programmes']:
        inicio, fim = (dt.datetime.fromisoformat(item[k]).astimezone(UTC)
                       for k in ('start', 'stop'))
        titulo = (item.get('title') or '').strip()
        if titulo and inicio < fim:
            grade[inicio] = (fim, titulo)
    return grade

def cindie(agora):
    grade = {}
    for deslocamento in range(-1, 4):
        dia = agora.date() + dt.timedelta(days=deslocamento)
        try:
            dados = consultar_json('https://epg.provider.plex.tv/grid?'
                                   f'channelGridKey=6685ad945ffde3f71a3977d5&date={dia}')
            for item in dados['MediaContainer']['Metadata']:
                titulo = (item.get('grandparentTitle') or item.get('title') or '').strip()
                for midia in item['Media']:
                    inicio, fim = (dt.datetime.fromtimestamp(midia[k], UTC)
                                   for k in ('beginsAt', 'endsAt'))
                    if titulo and inicio < fim:
                        grade[inicio] = (fim, titulo)
        except ERROS as erro:
            print('::warning::CINDIE TV', dia, type(erro).__name__)
    return grade


def gerar():
    agora = dt.datetime.now(UTC)
    anterior = ler(SAIDA, {k:(k,v) for k,v in CANAIS.items()}) if SAIDA.exists() else {}
    novos = {}
    for url, mapa in FONTES.items():
        try:
            novos.update(baixar(url, mapa))
        except (subprocess.CalledProcessError, OSError, EOFError, ET.ParseError, ValueError) as erro:
            print('::warning::Falha em', url, type(erro).__name__)
    novos['CINDIETV.br@HD'] = cindie(agora)
    for cid, slug in MUSICA.items():
        try:
            novos[cid] = musica(slug)
        except ERROS as erro:
            print('::warning::Falha em', slug, type(erro).__name__)
    tv = ET.Element('tv', {'generator-info-name':'kodi-epg-tcl'})
    for cid, nome in CANAIS.items():
        grade = novos.get(cid, {})
        if not any(fim > agora for fim, _ in grade.values()):
            grade = anterior.get(cid, {})
            print('::warning::Reutilizando a última grade de', nome)
        if not any(fim > agora for fim, _ in grade.values()):
            if cid in OPCIONAIS:
                print('::warning::Sem grade futura para', nome)
                continue
            sys.exit('Sem grade válida para '+nome+'. Arquivo anterior preservado.')
        ET.SubElement(ET.SubElement(tv, 'channel', id=cid), 'display-name').text = nome
        novos[cid] = grade
        print(nome, len(grade))
    for canal in tv.findall('channel'):
        cid = canal.get('id')
        grade = novos[cid]
        for inicio, (fim, titulo) in sorted(grade.items()):
            evento = ET.SubElement(tv, 'programme', channel=cid,
                                   start=inicio.strftime(FORMATO), stop=fim.strftime(FORMATO))
            ET.SubElement(evento, 'title').text = titulo
    ET.indent(tv)
    temporario = SAIDA.with_suffix('.tmp')
    ET.ElementTree(tv).write(temporario, encoding='utf-8', xml_declaration=True)
    ET.parse(temporario)
    os.replace(temporario, SAIDA)

if __name__ == '__main__':
    gerar()
