# Atualização em tempo real

O painel abre `ws://<host>/api/tempo-real` na rede local e `wss://<host>/api/tempo-real` em HTTPS. A autenticação usa o cookie HttpOnly já usado pelo painel. A origem precisa corresponder ao host, inclusive no túnel. O canal envia apenas `pronto`, `alteracao` e `pulso`; nunca envia mensagens nem números. Após `alteracao`, o navegador busca os dados pelas rotas HTTP existentes, que continuam verificando o papel e a atribuição da conversa.

Uma gravação confirmada no banco acorda as conexões do único worker do FastAPI. A fila de cada navegador comporta um aviso, evitando acúmulo quando várias mensagens chegam juntas. O servidor envia um pulso a cada 25 segundos e revalida usuário e JWT. O navegador reconecta com espera crescente até 30 segundos. Enquanto o canal está indisponível, usa consultas a cada 3 segundos; conectado, faz reconciliação a cada 60 segundos.

## Verificação

1. No computador da rede local, abra `http://<IP-DO-SERVIDOR>:18087/painel`. No DevTools > Rede > WS, confira `101 Switching Protocols` para `/api/tempo-real` e o quadro `pronto`.
2. Abra outra conta no celular e envie uma mensagem interna. O primeiro navegador deve receber `alteracao` e mostrar a mensagem sem esperar 3 segundos.
3. Repita em `https://painel.jangustavo.me/painel` depois de entrar no Cloudflare Access. O WS deve usar `wss://painel.jangustavo.me/api/tempo-real`, com a mesma origem. O Tunnel suporta WebSocket. Se o handshake falhar, confira a proteção Access da rota, o Tunnel e a opção WebSockets da zona Cloudflare.
4. Desconecte a rede por um instante e reconecte. A tela deve recuperar a conexão ou voltar ao polling durante a queda.

Esta implementação usa memória do processo e pressupõe o único worker definido no Dockerfile. Antes de rodar várias réplicas ou workers, será necessário um mecanismo de publicação entre processos. O domínio interno ainda será configurado depois; o cliente escolhe `ws` ou `wss` a partir do protocolo e host da página, sem domínio fixo no código.
