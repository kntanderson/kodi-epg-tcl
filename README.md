# Guia XMLTV para Kodi

O GitHub Actions consulta [BrazilTVEPG](https://github.com/limaalef/BrazilTVEPG) e [EPGShare](https://epgshare01.online/) às 00h23, 06h23, 12h23 e 18h23 UTC. O horário de execução pode variar. O arquivo guia.xml contém identificadores, nomes de canais, títulos e horários em UTC. O Kodi converte para a hora local.

Para executar manualmente, abra Actions → Atualizar guia → Run workflow na branch principal. O fluxo precisa de permissão de escrita em contents. Para testar localmente, execute `python3 guia.py` com curl e Python 3.11 ou superior. O programa mantém a última grade disponível de cada canal se a fonte estiver indisponível e ainda houver programação futura. Se faltar uma grade válida, a publicação é interrompida. Confira os avisos na aba Actions.

[Guia XMLTV](https://raw.githubusercontent.com/kntanderson/kodi-epg-tcl/main/guia.xml) · [Histórico de atualizações](https://github.com/kntanderson/kodi-epg-tcl/actions)
