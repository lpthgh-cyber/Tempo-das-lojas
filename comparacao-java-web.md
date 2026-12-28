# Java (JavaFX) × Web (HTML/CSS/JavaScript) — frontend do Tempo das Lojas

Pergunta do Gustavo, 28/12/2026, 01:53: "não seria melhor um java pro
frontend?" Decisão dele às 01:55: **manter em JavaScript (web)**.
Este documento é só a comparação; nada foi construído em Java.

## Comparação no nosso caso concreto

| Critério | JavaFX (desktop Java) | Web local (HTML/CSS/JS) |
|---|---|---|
| Runtime nos PCs das lojas | Nenhuma loja tem Java instalado: instalar e manter um segundo runtime em 6 PCs | Chrome já está em todos (o programa já o usa para DRE/Portal); servidor é o próprio Python |
| Ligação com o motor | O motor, os testes e o DPAPI são Python. JavaFX teria que falar com o backend Python por HTTP local — a mesma conversa que a web já faz | A página fala com o servidor Python em 127.0.0.1 (`/api/estado`, `/api/comando`, `/api/master`) reutilizando as mesmas funções dos botões Tkinter |
| Camadas | Adiciona uma camada (app Java) sem remover nenhuma: Python continuaria existindo por baixo | Remove a camada Tkinter; ficam Python (motor+servidor) e navegador (tela) |
| Visual e iteração | Estilo próprio do JavaFX; cada ajuste exige recompilar/redistribuir o app Java | CSS/HTML editáveis como arquivo; o visual aprovado (azul-marinho, faixa dourada) já está pronto e fotografado |
| Modo "programa instalado" | Janela desktop nativa | Chrome `--app=http://127.0.0.1:8765` abre sem barra de endereço, com atalho na área de trabalho — efeito prático igual para a loja |
| Manutenção/atualização | Dois artefatos para versionar (JAR Java + pacote Python) | Um pacote só; a pasta `web/` viaja dentro do mesmo zip |
| Offline | Funciona offline | Funciona offline: servidor e página são locais, zero pacotes/Node (só biblioteca padrão do Python) |

## Veredito

Para este programa, Java não resolve nenhum problema que exista e
cria dois novos: instalar/manter Java em 6 PCs e manter dois runtimes
conversando. A web local reaproveita motor, login (`usuarios.py`),
testes e o Chrome que a loja já usa. Por isso a decisão de 01:55
(JavaScript) está mantida e o protótipo v2 foi construído assim.
Se um dia o motor deixar de ser Python, a comparação merece ser refeita.
