# Plano de instalação e atualizações — Tempo das Lojas (6 lojas)

Documento de estudo, 28/12/2026. Nada aqui foi executado nas lojas ainda.
NH é o piloto. A v1.1 Tkinter continua estável; a v2 web entra em paralelo
e só vira oficial com aprovação do Gustavo.

## 1. Instalação inicial em cada PC de loja

Pacote único: `programa-tempo-lojas.zip` (mesmos arquivos para todas as
lojas). O que muda por loja é só o `config.json`:

- `loja`: nh, caxias, protasio, floresta, saoleopoldo ou canoas
- `chave_loja`: chave exclusiva daquela loja (nunca reutilizar entre lojas)
- `pasta_status`: pasta sincronizada daquela máquina (ver seção 2)
- `modo`: começar sempre em `seco`; `aplicar` só após validar
- `smtp`: remetente de redefinição de senha (sistema.horadopastel@gmail.com),
  com senha de app própria quando aplicável
- `respondedor_chamados`: `desligado` por padrão em todas

Precisa estar no PC antes de instalar:

- Windows com Python instalado (em NH foi via Microsoft Store)
- Google Chrome (o programa abre DRE/Portal nele, com leitura CDP)
- PDV MisterCheff instalado e Gestor de Pedidos iFood instalado
  (portas de leitura: PDV 9223, Gestor 9224 — confirmar em cada PC)
- Pasta sincronizada logada e sincronizando (ver seção 2)
- Usuários criados no programa (papel loja; Master só no PC do Gustavo)

Quem instala: hoje só o PC de NH está pareado com a Muse. Nos outros
cinco PCs há duas vias, e o Gustavo decide por loja:

1. Instalação local guiada: alguém na loja descompacta o pacote, roda o
   instalador/atalho e segue um roteiro curto em papel/WhatsApp, com a
   Muse acompanhando pelo que a pessoa lê na tela.
2. Pareamento prévio daquele PC com a Muse, e aí a instalação é remota.

Não prometer instalação remota numa loja sem pareamento confirmado.

Ordem sugerida: NH (piloto, validar v2 + mapa do Gestor) → loja com
gerente presente e PC mais estável → restantes, uma por vez, nunca duas
no mesmo pico.

## 2. Canal de distribuição de atualizações

Candidatos avaliados:

- **OneDrive** — já instalado e rodando no PC de NH (visto em 28/12).
  Candidato natural se a mesma conta/pasta puder ser usada nos 6 PCs.
- **Google Drive** — alternativa se o OneDrive não for viável nas outras
  lojas; exige instalar/logar em cada PC e cria um segundo sincronizador.

A pasta sincronizada carrega, numa subpasta `atualizacoes/`:

- o pacote da versão nova (zip)
- `versao.json`: número da versão, data, lista de arquivos, hash SHA-256
  do zip e assinatura HMAC-SHA256 do hash, calculada com a chave da loja
  (a mesma `chave_loja` do config; no PC do Gustavo, o mapa de chaves
  permite gerar/assinar para cada loja)

Sem hash + assinatura conferindo, o atualizador recusa o pacote. Isso
impede instalar arquivo corrompido pela sincronização ou pacote trocado.

## 3. Atualizador dentro do programa (a construir — ainda não existe)

Fluxo desenhado, a implementar e testar antes de qualquer rollout:

1. Ao iniciar (e por botão "Verificar atualização" na Visão Master),
   lê `versao.json` da pasta sincronizada.
2. Se a versão for maior que a local: baixa/copia o zip, confere
   SHA-256 e a assinatura HMAC com a `chave_loja`.
3. Descompacta numa pasta temporária, mantém cópia integral da versão
   anterior em `versoes-anteriores/<versao>/` para rollback.
4. Só troca os arquivos com o programa parado/fora do horário de
   operação; nunca no meio do pico. Se o agente estiver rodando,
   agenda para a próxima abertura.
5. Reinicia, roda a suíte rápida de autochecagem (import dos módulos)
   e, se falhar, volta automaticamente para a versão anterior.
6. Registra o evento (versão anterior → nova, hash, hora, resultado)
   em `atualizador.log` e no `status-<loja>.json`.

Estado em 28/12: este atualizador é **desenho documentado, não código**.
Não existe ainda em `tempo_lojas.py`/`app_tempo.py`/`interface_web.py`.

## 4. Rollout em etapas

1. NH piloto: instalar, rodar em seco 1–2 dias, validar tempos, fontes
   (DRE/Portal/PDV/Gestor) e o mapa de chamados do Gestor.
2. Só depois de NH estável: segunda loja, mesmo roteiro, em seco.
3. Uma loja por vez até as seis; `aplicar` é decisão separada, por loja.
4. Atualizações seguem a mesma escada: NH primeiro, janela de observação,
   depois as demais.

## 5. Decisões que são do Gustavo

- Qual conta/pasta sincronizada em cada PC (OneDrive pessoal/empresa?
  Google Drive?) — precisa ser a mesma estrutura nas 6 lojas + PC dele.
- Quem faz a instalação inicial nas outras cinco lojas (pessoa local
  guiada × pareamento prévio de cada PC).
- Janela permitida para atualizações automáticas (sugestão: antes das
  10:30 ou após as 23:00, nunca em pico).

## 6. Riscos e mitigações

| Risco | Mitigação |
|---|---|
| PC desligado na janela de atualização | Atualiza na próxima abertura; Master mostra versão por loja no status |
| Sincronização atrasada/parcial | Hash SHA-256 + assinatura HMAC; pacote incompleto é recusado |
| Atualização no meio do pico | Trava: só com programa parado ou fora do horário; senão agenda |
| Versão nova quebra | Rollback automático para a cópia anterior + log |
| Chave vazada/trocada entre lojas | Uma `chave_loja` por loja; assinatura não confere em outra loja |
| Dois sincronizadores brigando | Um só canal por PC, decidido antes da instalação |
| Loja sem internet na hora | Programa roda 100% local; só a atualização espera a sincronização |
