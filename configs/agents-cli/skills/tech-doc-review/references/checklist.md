# Checklist de revisão de documento técnico

Cada item tem um nome estável.

Use os nomes exatos no pedido de verificação e na comparação com o relatório anterior. Compare o item e o local de cada achado. Omita o nome do item no relatório.

## Como aplicar

- Confira todos os itens. Quando o domínio exigir, acrescente verificações específicas, como a de um padrão de identificador do setor.
  - Achados específicos do domínio são opcionais. A revisão independente não os exige nem os rejeita por esse motivo.

- Se um item não se aplica, não registre um achado. Explique ao engenheiro, apenas no chat, quais itens descartou e por quê.
  - Exemplo: um documento em que toda operação é de leitura não gera achado de `Idempotência em escritas`.

- Antes de classificar os achados, agrupe lacunas somente quando o item e a correção pedida forem os mesmos. Liste todos os locais afetados.
  - Lacunas do mesmo item com correções diferentes são achados separados.

  - Classifique o grupo pela maior gravidade encontrada nos locais afetados.

- Reúna todos os marcadores abertos em um único achado. Indique o local de cada marcador.
  - Se um campo contém apenas um marcador como "a definir", inclua-o nesse achado. Não o conte como aba vazia.

- Se uma aba ou seção estiver legível e sem dados abaixo do cabeçalho, registre um achado com o nome dela e continue a revisão das demais.
  - Considere vazias também as abas ou seções com apenas o cabeçalho ou espaços em branco.

- Quando o contrato de referência cobrir um achado, use o trecho correspondente na sugestão opcional.

## Itens para qualquer documento

1. **Caminho feliz** - endpoints, métodos, requisição e resposta.
2. **Caminhos de erro** - formato do corpo de erro e códigos 4xx (por exemplo 404 contra 500), não só 5xx.
   - Confira em que situação cada código aparece e quais erros permitem tentar de novo.

3. **Autenticação**
4. **Ambientes** - hosts, caminhos base, URL do token e um ambiente de teste ou homologação.
5. **Filtros e parâmetros** - obrigatório ou opcional, tipos, restrições, comportamento com filtro vazio e como os filtros se combinam (E ou OU).
6. **Enumerações** - valores permitidos no lugar de texto livre.
7. **Tipos dos campos** - todo campo, de entrada e de saída, tem tipo JSON (string, number, integer, boolean, object, array) com suas restrições (tamanho, padrão, faixa).
   - Nunca um tipo próprio de fornecedor, nem texto no lugar de número ou booleano.

8. **Datas e fuso** - formato explícito e fuso explícito (por exemplo, ISO 8601 em UTC com `Z`).
9. **Precisão decimal** - número de casas explícito.
10. **Nomes de campos** - nomes óbvios, ou com descrição e exemplo de uso.
11. **Paginação** - listas e lotes divididos em páginas que permanecem estáveis mesmo quando os dados mudam durante a consulta.
12. **Idempotência em escritas** - escritas e atualizações dizem o que acontece quando o mesmo pedido chega duas vezes.
13. **Consistência interna** - um nome, um tamanho e um tipo por campo entre seções e entre consulta e resposta.
   - O título de cada seção ou aba descreve corretamente o conteúdo.
   - Nenhuma regra que contradiga outra.

14. **Limite de requisições** - `429` e `Retry-After`.
15. **Marcadores abertos** - "a definir", "a ser customizado", "faz sentido?" e similares, sem diferenciar maiúsculas de minúsculas, todos em um achado só.
16. **Aba ou seção vazia** - ver a regra acima.

## Itens só para evento

Para um evento (por exemplo, AsyncAPI), os 3 itens abaixo substituem os itens só de HTTP.

- Os itens só de HTTP são `Caminho feliz` na parte de endpoints e métodos, os códigos de status de `Caminhos de erro` e `Limite de requisições`.

- Os itens compartilhados (tipos, datas, enumerações, nomes de campos, exemplos, idempotência) continuam valendo.

- Não registre achados exclusivos de HTTP.

17. **Garantia de entrega** - por exemplo, ao menos uma vez, o que obriga quem consome a descartar repetições.
18. **Ordem dos eventos** - se os eventos de uma mesma entidade chegam em ordem e qual chave os ordena.
19. **Versionamento do evento** - como o esquema evolui e como quem consome distingue versões.

## Exemplos genéricos para os achados

Exemplos inventados, só para mostrar o tom e o nível de detalhe. Não os copie para um relatório.

- O que falta: "O documento não diz o que a consulta de uma reserva devolve quando ela não existe."

  - Se não for resolvido: "Quem consome não sabe se deve tentar de novo ou avisar o cliente."

  - Exemplo, pois mostra o custo: "O app tenta de novo, a cada minuto, buscar uma reserva que nunca vai existir."

- O que falta: "A data de devolução não diz o formato nem o fuso horário."

  - Se não for resolvido: "`12/03/2027` pode ser lido como 3 de dezembro, e a multa de atraso é cobrada no mês errado."

  - Sugestão: "`2027-03-12T00:00:00Z` deixa claro o formato e o fuso."
