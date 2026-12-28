# FAQ — Programa Tempo das Lojas (Hora do Pastel)

Para quem trabalha na loja e para o gestor. Linguagem direta.

## Como entro no programa? Preciso de login?

Sim. **Cada pessoa cria o próprio login** na primeira vez:
clique em "Criar meu login", escolha um usuário e uma senha e
marque a sua loja. Depois é só entrar com esse usuário e senha.
Quem é da loja só enxerga a tela da própria loja. A senha fica
guardada de forma protegida (hash) — nem o gestor consegue vê-la.
Esqueceu a senha? Na tela de entrada, clique em **"Esqueci
minha senha"**: o programa manda um **código de 6 dígitos pro
seu e-mail**, válido por 30 minutos e de uso único, e você cria
a senha nova ali mesmo.

## Como o programa protege as contas e os dados?
- As senhas dos usuários nunca ficam gravadas em texto: ficam
  como um código forte (hash), que não dá pra reverter.
- Depois de 5 senhas erradas, a conta bloqueia por 10 minutos.
- O código de redefinição vale 30 minutos, serve uma vez só, e
  5 erros de código cancelam o pedido.
- Os segredos do arquivo de configuração (chave da loja e
  senha do e-mail do sistema) são cifrados pelo próprio
  Windows na primeira abertura: o arquivo deixa de mostrar
  qualquer segredo legível.
- Se o programa ficar 15 minutos sem uso, ele encerra a sessão
  e volta pra tela de login sozinho.
- Na Visão Master, loja com assinatura inválida ou sem
  atualizar há mais de 15 minutos aparece com alerta.
- Entradas, bloqueios e redefinições ficam registrados em
  `seguranca.log`, na pasta do programa (sem senhas).

## Uma loja consegue ver os dados de outra?

Não. O login de loja é **amarrado àquela loja**: quem é de
Caxias entra e só vê a tela de Caxias — sem Visão Master e sem
trocar de loja. Além disso, cada loja **assina** os próprios
números com uma chave exclusiva; se alguém adulterar o arquivo
de outra loja, a assinatura quebra e a tela do gestor mostra
"ASSINATURA INVÁLIDA" naquela linha.

## O que é este programa?

Ele cuida sozinho do **tempo de entrega exibido no iFood** da
loja. A cada 30 segundos ele olha quantos pedidos entraram,
quantos motoboys estão na rua e quantas entregas já foram
finalizadas, e ajusta o tempo para a loja não prometer o que não
consegue cumprir — nem ficar com tempo alto à toa perdendo venda.

## Por que o tempo subiu?

Entraram pedidos demais de uma vez (rajada). Não é só contagem:
pedido **grande e de valor alto pesa mais** — 4 ou 5 pedidos
grandes podem disparar a subida sem chegar a 8 pedidos. O
programa soma +15 min ao tempo para a cozinha e os motoboys
darem conta sem atrasar. É automático e temporário, e o ponto
exato da subida é **aprendido por loja** com o tempo: se a loja
sofreu com menos volume, ele passa a subir mais cedo.

## Por que o tempo não baixa logo que o pedido sai pra entrega?

Porque pedido despachado **não libera o motoboy** — ele continua
na rua. O tempo só baixa quando as entregas são **finalizadas** e
o motoboy volta a ficar livre. Quando isso acontece, o programa
baixa em até 30 segundos, sem esperar.

## O que o programa aprende sozinho?

O tempo que uma entrega leva para ir e voltar, por dia da semana
e horário, naquela loja. Com os dias, ele antecipa melhor as
subidas e descidas do tempo. Ele **não** muda as regras definidas
pelo gestor (abertura, tempo base e teto) — só calibra o ritmo.

## Apareceu um pop-up "iFood deslogado". O que eu faço?

1. Clique em OK.
2. Abra o Portal iFood no Chrome deste PC e **entre de novo**
   (e-mail/senha ou código, como de costume).
3. Pronto. O programa percebe que logou e volta a ajustar o
   tempo sozinho. Enquanto estiver deslogado, ele **não**
   consegue mudar o tempo — por isso o aviso repete a cada
   15 minutos.

## Preciso deixar algum programa aberto?

Sim, neste PC, durante o horário da loja:

- o **programa Tempo das Lojas** (esta tela);
- o **Chrome** com o DRE e o Portal iFood logados;
- o **PDV MisterCheff**;
- o **Gestor de Pedidos do iFood**.

Podem ficar **minimizados**. O programa lê tudo por dentro, não
precisa estar na tela. **Não feche** nenhum deles.

## Posso desligar o PC ou fechar o programa?

Não durante o expediente. Se o PC desligar ou o programa fechar,
o tempo do iFood fica parado no último valor. Feche tudo só
depois do fechamento da loja.

## O que é "modo seco" e "aplicar de verdade"?

- **Modo seco:** o programa só observa e registra o que faria.
  Não muda nada no iFood. É o modo de teste.
- **Aplicar de verdade:** ele muda o tempo no Portal sozinho.
  Quem liga esse modo é o gestor. Se você não sabe em qual modo
  está, **não mexa** — pergunte ao gestor.

## O tempo está errado e tem muito pedido. O que eu faço?

Não mude o tempo na mão sem avisar: o programa corrige na
próxima leitura e os dois brigam pelo mesmo botão. Avise o
gestor (Gustavo) pelo canal de sempre. Se o programa estiver
fechado, abra de novo e clique em **Iniciar**.

## O programa mexe em preço, cardápio ou pedido?

Não. Ele só lê pedidos e ajusta o **tempo de entrega exibido**.
Não aceita, não cancela e não despacha pedido; não altera preço
nem cardápio.

## E se cair a internet ou a luz?

Sem internet ele não lê nem ajusta nada; quando voltar, ele
retoma sozinho no próximo ciclo de 30 segundos. Os registros
ficam salvos no PC.

## Quem vê o que acontece na minha loja?

O gestor, na **Visão Master**: tempo exibido, pedidos, entregas
em trânsito e finalizadas, e se o iFood está logado. É a mesma
informação que já aparece nos relatórios diários da rede.

## Deu um erro que não está aqui. E agora?

Anote o que a tela de registro (parte de baixo do programa)
mostrou e avise o gestor. Não reinstale nem apague arquivos da
pasta do programa.
