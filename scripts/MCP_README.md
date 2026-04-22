# MCP Server - Processamento Direto via Assist IA (Cascade)

Este sistema utiliza o **MCP Server** para gerenciar o fluxo de paráfrases bíblicas diretamente na conversa com o Assist IA.

## 🎯 Fluxo de Trabalho (Atualizado)

```
┌─────────────┐      ┌──────────────┐      ┌─────────────┐
│   Você      │ ───▶ │  MCP Server  │ ───▶ │  Assist IA  │
│ (Instrução) │ ◀─── │  (Controle)  │ ◀─── │    (Eu)     │
└─────────────┘      └──────────────┘      └─────────────┘
                            │                     │
                            │               ┌─────────────┐
                            └─────────────▶ │ JSON Final  │
                                            └─────────────┘
```

## 🚀 Como Funciona

O servidor MCP (`mcp_server_stdio.py`) atua como uma ponte entre a base de dados de referência (RV1909) e os arquivos finais em `pt/parafraseadas/`.

### 1. Carregamento de Tarefas
Eu uso a ferramenta `load_chapter` para carregar todos os versículos de um capítulo específico do banco de dados para a fila de processamento.

### 2. Ciclo de Processamento
O processo é automatizado através de ferramentas que eu executo:
- `get_next_task`: Pego o próximo versículo pendente, incluindo o texto original e o prompt formatado.
- `submit_result`: Após gerar a paráfrase e o comentário, submeto o resultado que já atualiza o arquivo `.json` final.

### 3. Monitoramento
Você pode pedir o status a qualquer momento:
- "Qual o status do processamento?" (Eu chamarei `get_status`).

## 📁 Estrutura de Diretórios

```
/projetos/biblia-parafraseada/
├── scripts/
│   ├── mcp_server_stdio.py  # Servidor MCP (Principal)
│   ├── mcp_server.py        # Versão CLI (Legado/Manutenção)
│   └── mcp_history.db       # Banco de dados histórico (SQLite)
├── pt/parafraseadas/        # Arquivos JSON Finais (1cr/01.json, etc)
└── /tmp/mcp_server_state.json # Estado atual das tarefas
```

## 📋 Ferramentas Disponíveis (Para Mim)

| Ferramenta | Função |
|------------|-----------|
| `load_chapter` | Carrega um capítulo para a fila (aceita `force: true`) |
| `get_next_task` | Obtém o próximo versículo pendente |
| `submit_result` | Salva no JSON final e registra no histórico DB |
| `get_status` | Mostra progresso detalhado |
| `release_task` | Libera uma tarefa em caso de erro |

## � Monitoramento e Estatísticas

Você pode acompanhar o progresso e o consumo de tokens a qualquer momento.

### Comando de Status (CLI)
```bash
python scripts/mcp_server.py status
```

**O que é exibido:**
- **Progresso**: Total de tarefas, pendentes, em processamento e completadas.
- **Consumo de Tokens (Estimado)**: 
  - `Prompt`: Tokens enviados para a IA (contexto + instruções).
  - `Completion`: Tokens gerados pela IA (paráfrase + comentário).
  - `Total`: Soma acumulada de todo o projeto.

*Nota: A estimativa é baseada na proporção de 1 token para cada 4 caracteres.*

---

## 💡 Vantagens do Novo Fluxo

- **Controle de Custos**: O contador de tokens permite prever gastos com API.
- **Persistência Real**: O arquivo `mcp_history.db` garante que nunca processaremos o mesmo versículo duas vezes.

## ⚠️ Regras de Ouro Aplicadas

Cada tarefa recebida por mim já inclui:
1. **Ground Truth**: Texto da RV1909 como fonte única.
2. **Nominal Precision**: Verificação rigorosa de nomes próprios.
3. **Exegese Técnica**: Instruções para evitar repetições e focar em etimologia/Strong.
