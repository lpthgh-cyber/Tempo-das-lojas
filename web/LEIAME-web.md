# Interface web do Tempo das Lojas (v2 — protótipo)

A interface nova do programa, em HTML/CSS/JavaScript, servida
pelo próprio Python no PC da loja. O motor é o mesmo da v1.1;
só a tela muda.

## Como rodar o protótipo

1. Na pasta do programa, rode: `python web\interface_web.py`
2. O navegador abre sozinho em `http://127.0.0.1:8765/`
   (pra abrir sem o navegador: `--sem-navegador`; outra porta:
   `--porta 8770`).
3. Entre com o mesmo login do programa (o `usuarios.json` é
   compartilhado com a v1.1).

Sem o agente ligado, a tela roda em **modo demonstração**
(aviso amarelo no topo e dados simulados, marcados
`"demo": true`). Nada em demonstração é dado real.

**MODO FUNCIONAL (o jeito de rodar na loja):** rode
`web\iniciar-web-agente.bat` (ou `python web\interface_web.py
--agente`). O servidor passa a hospedar o **agente real** (o
mesmo `Agente` de `app_tempo.py`): a página mostra o estado
de verdade e os botões Iniciar/Pausar, a chave Seco/Aplicar e
os botões Chrome/PDV/Gestor/WhatsApp comandam o agente.
**Um só escritor:** nesse modo NÃO inicie o agente pela
janela do programa — dois agentes no Portal quebram a regra
de tempo. Pré-requisito igual ao de sempre: Chrome do
programa aberto (botão na própria página) com DRE e Portal
logados. Sem `--agente` e sem `--status`, a tela roda em
demonstração (dados simulados, marcados).

**Respostas dos chamados na tela:** abaixo dos indicadores, a
seção "Respostas pré-definidas dos chamados" lista os 12
tipos do banco (`respostas_chamados.json`) com o nível de
cada um (automático / acolhimento / só humano) e o texto
editável. Salvar grava no mesmo arquivo que o respondedor
lê — vale para os próximos chamados, sem reiniciar nada
além da página.

**Modo somente leitura ligado no agente (teste lado a lado):**
rode `python web\interface_web.py --status` no mesmo PC em
que o agente v1.1 está rodando. A tela passa a mostrar os
dados REAIS que o agente grava no `status-<loja>.json`
(tempo, pedidos, sessão, trânsito/finalizados), sem a faixa
de demonstração; se o status ficar velho, a tela avisa
"status do agente desatualizado". Os botões da página NÃO
comandam o agente nesse modo — só registram no log da web;
quem executa continua sendo o agente v1.1. (A chave do
respondedor continua valendo: ela grava na config.)

## O que já funciona

- Login com sessão por cookie (mesmo hash e bloqueio da v1.1)
- Painel da loja: tempo exibido, estado (chip), indicadores,
  registro ao vivo (atualiza a cada 2 s sem recarregar)
- Botões de comando (Iniciar, Pausar, Aplicar, Chrome, PDV,
  Gestor, WhatsApp) — em demonstração, só registram no log
- Visão Master (só papel master): lê os `status-*.json` da
  pasta de status configurada
- Cartão do respondedor de chamados mostrando o modo
  (desligado / seco / ativo) vindo da config — e com seletor
  pra trocar o modo na própria tela (grava na config)

## Respondedor de chamados (módulo `respondedor.py`)

O núcleo do robô de chamados já existe e está testado: lê os
chamados aguardando resposta, monta o texto do banco
(`respostas_chamados.json`) e age pelo modo da loja —
desligado nem consulta; seco só rascunha e registra; ativo
envia sozinho apenas os tipos automáticos, manda o
acolhimento dos tipos "inicial" e deixa os "humano" pra
loja. Falta ligar a fonte real: a leitura da tela de
chamados do Gestor de Pedidos (mapa de telas a fazer com o
Gestor aberto no PC da loja). Sem esse mapa, nada é enviado.

## Modo aplicativo do Chrome (janela de aplicativo)

Pra página parecer programa instalado, sem barra de endereço:

- Rode `web\abrir-web-app.bat`: ele sobe o servidor (minimizado)
  e abre o Chrome com `--app=http://127.0.0.1:8765/`.
- Atalho na área de trabalho: criar atalho para esse `.bat`
  (ou para o Chrome com o argumento `--app=...` acima), nome
  "Tempo das Lojas" — é esse atalho que a loja usa no dia a dia.

## Refinos de interface aplicados nesta revisão (28/12)

- Números maiores no cartão do tempo (64 px) e nos indicadores
  (22 px), rótulos com mais contraste — leitura de balcão, de pé.
- Estados por cor mantidos (chip ABERTURA/BASE/RAJADA/PRÉ e
  sessão verde/vermelha), agora com transição suave de cor.
- Atualização sem piscar: o fetch continua a cada 2 s, mas o
  registro só é redesenhado quando o texto muda e a rolagem do
  usuário é preservada (só acompanha o fim se já estiver no fim).
- Foco visível (contorno dourado) em botões, campos e seletor —
  dá pra operar pelo teclado.
- Layout adaptável: grade 4 → 3 → 2 colunas conforme a largura;
  em tela estreita a barra lateral vai para o topo.
- `prefers-reduced-motion`: quem configurou redução de movimento
  no sistema fica sem transições.

Ideias estudadas e não aplicadas (ficam pra depois do teste em NH):
modo escuro da área de conteúdo, sons de alerta na própria página
(hoje o alerta de sessão é do agente) e gráfico do dia na tela.

## O que falta pra virar a interface oficial

- Ligar o provedor de estado e os comandos ao agente real
  (as mesmas funções que os botões da v1.1 chamam)
- Testar o modo aplicativo no PC da loja (NH piloto) antes de
  trocar a padrão

## Segurança

- O servidor escuta **só em 127.0.0.1** (o próprio PC); não
  fica acessível da rede da loja nem da internet.
- Cookie de sessão `HttpOnly` + `SameSite=Strict`; token
  aleatório de 64 caracteres por login.
