# Revisão técnica: <título do documento>

<!--

Copie o texto fora dos comentários HTML e preencha os campos entre `<...>`.

Regras que o script de verificação confere:

- Um único título `## Resumo executivo`, antes de qualquer faixa.

- Use os demais títulos `## ` apenas para as 3 faixas abaixo, na ordem indicada. Omita faixas sem achados.

- A linha "Resolvidos" tem menos de 30 palavras.

Regras que o script não confere:

- A linha "**Fonte revisada:**" vem logo depois do título. Uma nova execução a compara com a do relatório anterior.

- A linha "Resolvidos" e a marca "recorrente" só existem numa nova execução com relatório anterior.

- Limite cada bullet a 32 palavras e 256 caracteres. Para uma lacuna longa, escreva um bullet principal curto e um fato por sub-bullet. Separe-os com uma linha em branco.

Linguagem simples, sempre que possível:

- Escreva para alguém da equipe de produto sem formação técnica. Comece cada bullet principal com uma frase sem jargão.

- Nomes de campo, códigos de tabela do SAP, tipos e expressões regulares vão em sub-bullets, nunca na primeira frase.

- Defina os termos técnicos essenciais no glossário do resumo. Veja [seleção e ordem dos termos](../../doc-sections-standards/SKILL.md).

- Ruim: "`updatedAt` é DATS, sem fuso". Bom: "A data de alteração não traz a hora nem o fuso horário", com `updatedAt` e DATS num sub-bullet.

Menos é mais:

- Omita o item do checklist de cada achado. Só quem revisa precisa dele.

-->

**Fonte revisada:** <ID do arquivo no Drive, ou caminho local do arquivo>

**Resolvidos desde o último relatório:** <N> achados corrigidos: <título 1>; <título 2>; <título 3>.

<!-- Sem relatório anterior, ou com 0 corrigidos, a linha não existe. -->

Olá, time! O resumo traz o contexto da revisão e um glossário. Depois, agrupamos os achados em 3 faixas, do que bloqueia a integração às boas práticas.

Cada achado explica o que falta e o que acontece se a lacuna persistir. Vocês decidem como resolver.

## Resumo executivo

**Contexto:** <o que o documento define, quem o escreveu e para quem, em 1 a 3 frases sem jargão.>

**Demandas:** <as demandas que o documento define, uma por bullet.>

- **<Nome da demanda>:** <o que ela entrega e para quê. Exemplo: "Notas por CNPJ: lista as notas fiscais emitidas para um cliente.">

**Veredito:** <uma frase sem jargão. Exemplo: "Ainda não dá para começar a integração: 4 definições travam o desenvolvimento.">

- **Bloqueia (<N>):** o que impede o nosso time de começar ou terminar a integração.

  - <Título do achado>: impede <a etapa que não começa ou não termina>.

- **Gera dúvida (<N>):** <uma frase sobre o que esses achados têm em comum>.

- **Boa prática (<N>):** <uma frase sobre o que esses achados têm em comum>.

**Glossário:**

- **<Termo>:** <o que significa, em uma frase simples. Exemplo: "Paginação: devolver uma lista longa em partes, página a página.">

<!--

- Fora do glossário, o resumo não traz nome de campo nem detalhe técnico.

- Uma demanda é cada consulta, operação ou evento que o documento define. Use o nome que o documento dá a ela.

- Inclua siglas do domínio quando a definição ajudar o leitor. Omita o glossário quando nenhum termo precisar de definição.

- Um sub-bullet por achado de Bloqueia, com no máximo 12 palavras sobre o que ele impede.

- Omita faixas sem achados. Depois dos cortes por tamanho, confira se os números do resumo correspondem aos achados do relatório.

-->

## Bloqueia

<!-- Sem isso, não conseguimos iniciar ou terminar uma etapa da integração. Liste primeiro os achados que afetam mais locais. Em caso de empate, siga a ordem do checklist. -->

### <Título curto, em linguagem simples> [recorrente]

- **O que falta:** <o que falta ou está ambíguo no documento, numa frase sem jargão>.

  - <Um detalhe técnico por sub-bullet: campo, aba, tipo, valor.>

- **O que bloqueia:** <a etapa do nosso time que não começa ou não termina, e por quê>.

- **Exemplo (opcional):** <um caso concreto do que dá errado se a lacuna ficar>.

- **Sugestão (opcional):** <como poderia ficar: um exemplo inventado e genérico, ou o trecho do contrato de referência>.

- **Onde:** <aba, seção ou operação 1>; <aba, seção ou operação 2>

- **Etiqueta:** já reportado - <link do comentário ou da mensagem onde foi levantado>

<!--

- Inclua "Exemplo" apenas se a equipe de produto precisar de mais detalhes para entender o custo descrito em "O que bloqueia". Use valores inventados.

- "O que bloqueia" existe só nesta faixa. Nas outras, o mesmo lugar se chama "Se não for resolvido".

- Inclua "Sugestão" só quando ajudar o time a decidir. Apresente uma opção sem impor a solução. Nunca copie a sugestão do documento revisado.

- "[recorrente]" no título aparece só numa nova execução, quando o achado do relatório anterior continua sem correção.

  Se o time corrigiu apenas parte de um achado agrupado, liste em "Onde" só os locais em que o problema persiste.

- A linha "Etiqueta" é opcional e traz UMA das duas etiquetas, só quando o comentário ou a conversa tocou a lacuna:

  - já reportado - <link>

  - respondido fora do doc - <link>

- "respondido fora do doc" pede, com cordialidade, que o time escreva a resposta no documento. Exemplo de frase:

  "Vimos a resposta no link acima, obrigado! Podem escrevê-la também no documento? Assim ela fica valendo para todo mundo."

-->

## Gera dúvida

### <Título curto, em linguagem simples>

- **O que falta:** <...>

- **Se não for resolvido:** <o custo de deixar como está: o que o nosso time precisa adivinhar, e o risco de adivinhar errado>.

- **Exemplo (opcional):** <...>

- **Sugestão (opcional):** <...>

- **Onde:** <...>

## Boa prática

### <Título curto, em linguagem simples>

- **O que falta:** <...>

- **Se não for resolvido:** <...>

- **Exemplo (opcional):** <...>

- **Sugestão (opcional):** <...>

- **Onde:** <...>
