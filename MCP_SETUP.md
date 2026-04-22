# Configuração MCP para Bible Paraphraser

## O que é MCP?

MCP (Model Context Protocol) permite que o editor (Windsurf/Cursor) se comunique diretamente com servidores especializados. No nosso caso, o MCP Server gerencia as tarefas de paráfrase bíblica.

## Como Funciona

```
Editor (Windsurf) <--> MCP Server <--> Cascade (Eu) <--> JSON Files
```

1. **Editor** solicita próxima tarefa via MCP
2. **MCP Server** fornece o prompt com Ground Truth
3. **Cascade** (eu) gero a paráfrase seguindo as regras
4. **MCP Server** atualiza o arquivo JSON
5. **Editor** mostra o resultado

## Configuração

### 1. Arquivo de Configuração

O arquivo `.windsurf/mcp_config.json` já foi criado:

```json
{
  "mcpServers": {
    "bible-paraphraser": {
      "command": "python3",
      "args": ["/projetos/biblia-parafraseada/scripts/mcp_server_stdio.py"],
      "env": {
        "PYTHONPATH": "/projetos/biblia-parafraseada/scripts"
      }
    }
  }
}
```

### 2. Reiniciar o Editor

Após criar/editar o arquivo de configuração:

1. **Feche completamente** o Windsurf/Cursor
2. **Reinicie** o editor
3. O MCP Server será iniciado automaticamente

### 3. Verificar Conexão

No editor, você deverá ver o MCP Server "bible-paraphraser" conectado.

## Usando no Editor

### Comandos Disponíveis

O MCP Server expõe estas ferramentas:

1. **load_chapter**
   - Carrega um capítulo para processamento.
   - Parâmetros: `book` (string), `chapter` (int), `force` (boolean, opcional).
   - **Nota**: Por padrão, ele pula versículos já registrados no `mcp_history.db`.

2. **get_next_task**
   - Obtém a próxima tarefa pendente.
   - Retorna o prompt formatado com o texto original da RV1909.

3. **submit_result**
   - Submete o resultado gerado.
   - Parâmetros: `task_id` (string), `result` (object).
   - **Ação**: Atualiza o JSON final e registra no histórico persistente.

4. **get_status**
   - Retorna estatísticas detalhadas (pendentes, completados, total).

5. **heartbeat**
   - Renova o bloqueio de uma tarefa para evitar que expire.

6. **release_task**
   - Libera uma tarefa de volta para o pool (útil se você cancelar o processamento).

---

## Vantagens do MCP

- **Integração Nativa**: Tudo dentro do chat do Windsurf/Cursor.
- **Persistência com SQLite**: O histórico em `scripts/mcp_history.db` garante que você nunca perca o progresso.
- **Integridade de Nomes**: O prompt é gerado com os nomes exatos da fonte de verdade (RV1909).
- **Sem Repetição**: O sistema detecta automaticamente o que já foi feito.

## Troubleshooting

### Servidor não inicia
- Verifique se o Python 3 está instalado.
- Confirme se o caminho em `args` no `.windsurf/mcp_config.json` está correto para o seu ambiente.
- Reinicie o editor completamente.

### Estado e Histórico
- O estado da sessão atual fica em `/tmp/mcp_server_state.json`.
- O histórico permanente de todos os versículos processados fica em `scripts/mcp_history.db`.
- Para refazer um capítulo já pronto, use `force: true` no `load_chapter`.

## Próximos Passos

1. Configure o MCP no seu editor.
2. Carregue um capítulo (ex: `1cr 15`).
3. Peça ao Assist IA para "processar as próximas tarefas".
4. Acompanhe o progresso via `get_status`.
