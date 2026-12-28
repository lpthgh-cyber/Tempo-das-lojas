# Fluxo real — acordo de atraso no iFood (Gestor de Pedidos)

Pesquisa de 2026-12-28 (vídeos oficiais iFood Decola, cartilha
oficial ilustrada, blog de parceiros, centrais de integradores
que espelham a mesma negociação e um caso real no Reclame
Aqui). Objetivo: educar o agente respondedor — o que ele vai
encontrar na tela quando o mapa do Gestor for feito.

## Fontes principais

- Vídeo oficial "Ferramenta de negociação de tempo de entrega
  e Uso do Chat" (iFood para Parceiros), incorporado na seção
  Acordo de atraso do artigo de política de cancelamento:
  https://blog-parceiros.ifood.com.br/politica-cancelamento-pedidos/
- Cartilha oficial passo a passo "Negociação em caso de
  atraso" (PDF com as telas do Gestor):
  https://blog-parceiros.ifood.com.br/wp-content/uploads/2022/05/negociacao-em-caso-de-atraso.pdf
- Artigo companion: https://blog-parceiros.ifood.com.br/negociacao-atraso/
- Reel oficial com gravação de tela das "Ferramentas de
  Negociação" no app do parceiro (caso Maick Burger,
  20/08/2025): https://www.instagram.com/reel/DNlGqfDvqsV/

## O fluxo (da solicitação à confirmação)

0. **Pré-condição:** o acordo de atraso só existe para
   **entrega própria**. Plano Entrega é avaliado direto pelo
   iFood. O iFood dá 10 min de tolerância além da previsão
   antes de o cliente poder pedir novo prazo.
1. **O cliente dispara:** no app, informa atraso e escolhe
   entre verificar o status com a loja ou solicitar o
   cancelamento. Pedido é "atrasado" com +10 min sobre o
   estimado no preparo ou +15 min em rota.
2. **A notificação cai no Gestor** e o relógio oficial da
   loja (5 min) começa. (A regra da casa do Gustavo é
   responder em até 2 min — margem interna, não é o prazo
   da tela.)
3. **Tela da negociação — duas opções (cartilha oficial):**
   - **"Preciso de mais tempo"**
   - **"Pedido não será mais entregue"** (cancela e o
     cliente é notificado)
   Na política atual equivale a: negociar novo tempo
   informando o motivo × aceitar o cancelamento × não
   responder.
4. **Propor = minutos + motivo.** Clicando em "Preciso de
   mais tempo", abre janela para selecionar a nova previsão:
   acréscimo de **5 a 60 min** (cartilha 2022) — o artigo
   oficial de 2025 fala em **10 a 30 min**. ⚠️ Divergência
   entre fontes oficiais: confirmar a faixa na tela real no
   mapeamento. A loja também **escolhe o motivo do atraso
   numa lista** (exemplos reais: "loja com muito movimento",
   "pedido já saiu para entrega", "Entregador já está no
   endereço"). Sem motivo válido, o iFood recusa a
   contraproposta e a loja responde de novo.
5. **O cliente decide:** o iFood monta a mensagem (motivo +
   minutos). Mensagem real (caso 24/10/2024): "Sentimos
   muito pelo atraso do seu pedido. De acordo com a loja, o
   motivo do atraso é 'Entregador já está no endereço' e,
   por isso, seu pedido deve chegar em até 10 min. Você
   aceita esperar ou prefere cancelar esse pedido?" O
   cliente tem até 5 min para aceitar ou recusar; o
   cancelamento só ocorre se ele recusar E confirmar.
   Aceitou → a previsão vira nova faixa de horário (e pode
   ser renegociada se atrasar de novo).
6. **Silêncio = perda:** 5 min sem resposta no Gestor e o
   cliente é avisado de que a loja não respondeu e escolhe
   aguardar ou cancelar; na política atual, libera o
   cancelamento pelo cliente.
7. **Paralelo — chat:** no Gestor, pedido em andamento →
   "Entrar em contato" → Chat. É onde ficam as Ferramentas
   de Negociação (reenviar item, reembolsar valor, cupom) e
   onde o banco de textos do respondedor atua.

## Consequência para o respondedor (desenho)

- O cancelamento por demora **não é texto livre**: é ação
  estruturada — clicar "Preciso de mais tempo", selecionar
  os minutos de `propor_novo_prazo()` e selecionar o motivo
  na lista. Regra de motivo inicial (a confirmar na tela):
  não saiu + cozinha carregada → "loja com muito movimento";
  saiu → "pedido já saiu para entrega"; motoboy no endereço
  → "Entregador já está no endereço".
- Os minutos propostos precisam encaixar na faixa
  selecionável da tela (confirmar 5–60 ou 10–30 no
  mapeamento); o piso >10 min da regra do Gustavo é
  compatível com as duas faixas.
- O **Farol da Operação** (Gestor e App do Parceiro) mostra
  em tempo real cancelamentos e acordos de atraso — fonte
  de conferência do desfecho.
