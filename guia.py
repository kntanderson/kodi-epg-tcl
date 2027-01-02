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
ORDEM = {
    1: ('LamoreRockShowWebTV.br', 'Lamore Rock Show WebTV'),
    2: ('QelloConcertsbyStingray.ca', 'Qello Concerts by Stingray'),
    3: ('StingrayClassicRock.ca', 'Stingray Classic Rock'),
    4: ('StingrayAlternative.ca', 'Stingray Alternative'),
    5: ('StingrayFlashback70s.ca', 'Stingray Flashback 70s'),
    6: ('Totalmusic80s.uk@HD', 'Totalmusic 80s'),
    7: ('Totalmusic2000s.uk@HD', 'Totalmusic 2000s'),
    8: ('StingrayGreatestHits.ca', 'Stingray Greatest Hits'),
    9: ('ComedyCentral.us', 'Comedy Central US'),
    10: ('SNLVault.us', 'SNL Vault'),
    11: ('MrBeanLiveAction.uk', 'Mr Bean Live Action'),
    12: ('ComedyDynamics.us', 'Comedy Dynamics'),
    13: ('Lke.br', 'Canal Like'),
    14: ('SonyChannel.br@SD', 'Sony Channel'),
    15: ('AXN.br@SD', 'AXN'),
    16: ('MyTimeMovieNetwork.br', 'MyTime Movie Network Brasil'),
    18: ('DoctorWhoClassic.us', 'Doctor Who Classic'),
    19: ('AMCThrillers.us', 'AMC Thrillers'),
    20: ('DarkMatterTV.us', 'Dark Matter TV'),
    21: ('TheWalkingDeadUniverse.us', 'The Walking Dead Universe'),
    22: ('ScaresbyShudder.us', 'Scares by Shudder'),
    23: ('CampSpoopy.us', 'Camp Spoopy'),
    24: ('PlayTV.br@SD', 'Play TV'),
    26: ('GameShowCentral.us', 'Game Show Central'),
    27: ('MonsterJam.us', 'Monster Jam'),
    28: ('History.br@SD', 'History'),
    29: ('HistoryHit.uk@SD', 'History Hit'),
    30: ('DocumentaryPlus.us@US', 'Documentary+'),
    31: ('BloombergOriginals.us', 'Bloomberg Originals'),
    32: ('Unidentified.us', 'Unidentified'),
    33: ('EnglishClubTV.uk', 'English Club TV'),
    34: ('CanalUOL.br@SD', 'Canal UOL'),
    35: ('TVBrasil.br@SD', 'TV Brasil'),
    36: ('CanalGov.br', 'Canal Gov'),
    37: ('RedeBrasil.br', 'Rede Brasil'),
}

def mapa(origens):
    return {origem: ORDEM[i] for i, origem in origens.items()}

PLEX = {2:'Qello.Concerts', 10:'SNL.Vault', 12:'Comedy.Dynamics',
        18:'Classic.Doctor.Who', 19:'AMC.Thrillers', 20:'Dark.Matter.TV',
        21:'The.Walking.Dead.Universe', 22:'Scares.by.Shudder', 23:'Camp.Spoopy',
        26:'Game.Show.Central', 27:'Monster.Jam', 29:'History.Hit', 30:'Documentary+',
        31:'Bloomberg.Originals', 32:'Unidentified'}
FONTES = {
    'https://raw.githubusercontent.com/limaalef/BrazilTVEPG/main/claro.xml':
        mapa({13:'LIKE', 14:'SONY CHANNEL', 15:'AXN', 24:'PLAY TV', 28:'HISTORY',
              34:'CANAL UOL', 35:'TV BRASIL', 36:'Canal GOV HD'}),
    BASE+'PLEX1.xml.gz': mapa({i:'plex.tv.'+v+'.plex' for i,v in PLEX.items()}),
    BASE+'US2.xml.gz': mapa({9:'Comedy.Central.HD.us2'}),
    'https://dearbulut.github.io/iptv/epg/guide.xml.gz':
        mapa({i:ORDEM[i][0].split('@')[0] for i in [1,3,4,5,8,11,16,33,37,*PLEX]}),
}
CANAIS = dict(ORDEM.values())
MUSICA = {'Totalmusic80s.uk@HD': 'totalmusic80s', 'Totalmusic2000s.uk@HD': 'totalmusic00s'}
OPCIONAIS = set(CANAIS) - {ORDEM[i][0] for i in (24,29,30,34,35)}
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

def gerar():
    agora = dt.datetime.now(UTC)
    anterior = ler(SAIDA, {k:(k,v) for k,v in CANAIS.items()}) if SAIDA.exists() else {}
    novos = {}
    for url, mapa in FONTES.items():
        try:
            for cid, grade in baixar(url, mapa).items():
                if any(fim > agora for fim, _ in grade.values()):
                    novos.setdefault(cid, grade)
        except (subprocess.CalledProcessError, OSError, EOFError, ET.ParseError, ValueError) as erro:
            print('::warning::Falha em', url, type(erro).__name__)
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
        grade = {i:v for i,v in grade.items() if v[0] > agora-dt.timedelta(days=1)
                 and i < agora+dt.timedelta(days=8)}
        if not grade:
            continue
        ET.SubElement(ET.SubElement(tv, 'channel', id=cid), 'display-name').text = nome
        novos[cid] = grade
        print(nome, len(grade))
    for canal in tv.findall('channel'):
        cid = canal.get('id')
        grade = novos[cid]
        horarios = sorted(grade)
        for j, inicio in enumerate(horarios):
            fim, titulo = grade[inicio]
            if j+1 < len(horarios):
                fim = min(fim, horarios[j+1])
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
