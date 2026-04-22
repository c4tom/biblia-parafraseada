# Regras de Ouro - Bible Paraphraser

Este documento é a fonte de verdade para a geração de paráfrases e comentários bíblicos. Siga estas diretrizes rigorosamente em cada versículo.

## 1. Paráfrase Literária Fiel
- **Linguagem**: Moderna, clara e simples. Remova arcaísmos ("tu", "vós", "gerou a") quando possível, mas mantenha a dignidade do texto.
- **Objetivo**: Facilitar o entendimento imediato sem perder a essência espiritual.
- **Tom**: Narrativo e imersivo.

## 2. Comentário Exegético (Análise Técnica)
- **Regra de Ouro**: PROIBIDO repetir o texto da paráfrase ou do versículo original no comentário.
- **Ancoragem Original**: Para cada termo-chave, use obrigatoriamente o formato: `Termo em Português (transliteração hebraica/grega - 'significado/raiz')`.
- **Tags de Formatação**:
  - Números Strong: `<stg>H1234</stg>` ou `<stg>G1234</stg>`.
  - Termos Originais: `<hbr>טקסט</hbr>` (Hebraico) ou `<grg>text</grg>` (Grego).
  - Transliteração: `<trn>transliteração</trn>`.
- **Conteúdo**: Foque em etimologia de nomes próprios, análise de verbos principais (ações) e contexto histórico ou conexões teológicas com outros livros.

## 3. Integridade de Nomes (Ground Truth)
- **Fonte**: Use APENAS os nomes presentes no campo `reference_text` (Bíblia RV1909).
- **Precisão Nominal**: 100%. PROIBIDO trocar letras (ex: 'S' por 'Z'), traduzir nomes próprios ou adicionar personagens que não constam no versículo.
- **Constantes**: Trate nomes próprios como etiquetas técnicas imutáveis.

## 4. Estrutura de Saída (JSON)
O resultado deve ser um objeto JSON único e válido:
```json
{
  "verseNumber": [Número],
  "parafrase": "[Texto da paráfrase]",
  "comentario": "[Análise exegética com tags]",
  "referencias": ["[Livro Capitulo:Verso]", "..."],
  "temas": ["[Tema 1]", "..."],
  "personagens": ["[Nome 1]", "..."]
}
```
- **JSON estrito**: Use apenas aspas duplas, sem quebras de linha dentro das strings, sem vírgulas extras ao final.

## 5. Processamento de Genealogias
Em capítulos marcados como genealogia (1Cr, 2Cr, Esd, Nee), a atenção à precisão nominal deve ser redobrada. Mantenha as relações de parentesco exatamente como descritas.
