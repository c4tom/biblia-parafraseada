#!/usr/bin/env python3
"""
MCP Server com comunicação stdio para integração com editores.
Implementa o protocolo MCP JSON-RPC via stdin/stdout.
"""

import json
import sys
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import threading
import time

# Configuração - Detecta Windows/Linux
import os

if os.name == "nt":  # Windows
    REFERENCE_BIBLE = Path(
        "P:/app-webs/biblia-parafraseada-febe-gemini/frontend/public/assets/biblias/ARAi.sqlite"
    )
    LIVROS_JSON = Path("P:/biblia-parafraseada/pt/livros.json")
    PARAFRASEADAS_DIR = Path("P:/biblia-parafraseada/pt/parafraseadas")
else:  # Linux/Unix
    REFERENCE_BIBLE = Path(
        "/projetos/app-webs/biblia-parafraseada-febe-gemini/frontend/public/assets/biblias/ARAi.sqlite"
    )
    LIVROS_JSON = Path("/projetos/biblia-parafraseada/pt/livros.json")
    PARAFRASEADAS_DIR = Path("/projetos/biblia-parafraseada/pt/parafraseadas")
    HISTORY_DB = Path("/projetos/biblia-parafraseada/scripts/mcp_history.db")


@dataclass
class VerseTask:
    """Tarefa de processamento de versículo."""

    book_abbrev: str
    chapter: int
    verse: int
    reference_text: str
    status: str = "pending"
    created_at: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    client_id: Optional[str] = None
    lock_expires_at: Optional[str] = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now().isoformat()

    def is_locked(self) -> bool:
        """Verifica se a task está bloqueada por outro cliente."""
        if self.status != "processing" or not self.lock_expires_at:
            return False
        try:
            expires = datetime.fromisoformat(self.lock_expires_at)
            if datetime.now() > expires:
                self.status = "pending"
                self.client_id = None
                self.lock_expires_at = None
                return False
            return True
        except:
            return False

    def acquire_lock(self, client_id: str, timeout_minutes: int = 10) -> bool:
        """Adquire lock para esta task."""
        if self.status == "completed":
            return False
        if self.status == "pending" or not self.client_id:
            self.status = "processing"
            self.client_id = client_id
            self.lock_expires_at = (
                datetime.now() + timedelta(minutes=timeout_minutes)
            ).isoformat()
            return True
        elif self.client_id == client_id:
            self.lock_expires_at = (
                datetime.now() + timedelta(minutes=timeout_minutes)
            ).isoformat()
            return True
        return False

    def release_lock(self, client_id: str) -> bool:
        """Libera o lock da task."""
        if self.client_id == client_id:
            self.status = "pending"
            self.client_id = None
            self.lock_expires_at = None
            return True
        return False


class BibleMcpServer:
    """MCP Server para gerenciamento de paráfrases bíblicas via stdio."""

    def __init__(self):
        self.tasks: List[VerseTask] = []
        self.current_task: Optional[VerseTask] = None
        # State file - ajusta para Windows/Linux
        if os.name == "nt":  # Windows
            # Tenta primeiro C:/temp, senão C:/tmp
            if Path("C:/temp").exists():
                self.state_file = Path("C:/temp/mcp_server_state.json")
            else:
                Path("C:/temp").mkdir(parents=True, exist_ok=True)
                self.state_file = Path("C:/temp/mcp_server_state.json")
        else:  # Linux/Unix
            self.state_file = Path("/tmp/mcp_server_state.json")
        
        self._init_history_db()
        self._load_state()

        # Carrega dados dos livros
        with open(LIVROS_JSON, "r", encoding="utf-8") as f:
            self.books = {b["abbrev"].lower(): b for b in json.load(f)["books"]}

        # Mapeamento ID -> book_number
        self.id_to_book_number = {
            1: 10,
            2: 20,
            3: 30,
            4: 40,
            5: 50,
            6: 60,
            7: 70,
            8: 80,
            9: 90,
            10: 100,
            11: 110,
            12: 120,
            13: 130,
            14: 140,
            15: 150,
            16: 160,
            17: 190,
            18: 220,
            19: 230,
            20: 240,
            21: 250,
            22: 260,
            23: 290,
            24: 300,
            25: 310,
            26: 330,
            27: 340,
            28: 350,
            29: 360,
            30: 370,
            31: 380,
            32: 390,
            33: 400,
            34: 410,
            35: 420,
            36: 430,
            37: 440,
            38: 450,
            39: 460,
            40: 470,
            41: 480,
            42: 490,
            43: 500,
            44: 510,
            45: 520,
            46: 530,
            47: 540,
            48: 550,
            49: 560,
            50: 570,
            51: 580,
            52: 590,
            53: 600,
            54: 610,
            55: 620,
            56: 630,
            57: 640,
            58: 650,
            59: 660,
            60: 670,
            61: 680,
            62: 690,
            63: 700,
            64: 710,
            65: 720,
            66: 730,
        }

    def _load_state(self):
        """Carrega o estado do servidor de arquivo."""
        if self.state_file.exists():
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    state = json.load(f)
                    self.tasks = []
                    for task_data in state.get("tasks", []):
                        task = VerseTask(**task_data)
                        self.tasks.append(task)
            except Exception as e:
                print(f"Aviso: Não foi possível carregar estado: {e}", file=sys.stderr)
                self.tasks = []

    def _save_state(self):
        """Salva o estado do servidor em arquivo."""
        try:
            state = {
                "tasks": [asdict(task) for task in self.tasks],
                "current_task": asdict(self.current_task)
                if self.current_task
                else None,
            }
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Aviso: Não foi possível salvar estado: {e}", file=sys.stderr)

    def _init_history_db(self):
        """Inicializa o banco de dados histórico."""
        try:
            conn = sqlite3.connect(HISTORY_DB)
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS history (
                    task_id TEXT PRIMARY KEY,
                    book TEXT,
                    chapter INTEGER,
                    verse INTEGER,
                    prompt_tokens INTEGER DEFAULT 0,
                    completion_tokens INTEGER DEFAULT 0,
                    total_tokens INTEGER DEFAULT 0,
                    completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Erro ao inicializar histórico: {e}", file=sys.stderr)

    def _is_processed(self, task_id: str) -> bool:
        """Verifica se uma tarefa já foi processada no histórico."""
        try:
            conn = sqlite3.connect(HISTORY_DB)
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM history WHERE task_id = ?", (task_id,))
            result = cursor.fetchone()
            conn.close()
            return result is not None
        except:
            return False

    def _estimate_tokens(self, text: str) -> int:
        """Estimativa simples de tokens (1 token ~ 4 caracteres)."""
        return len(text) // 4

    def _mark_as_completed(self, task: VerseTask):
        """Marca uma tarefa como completada no histórico com estimativa de tokens."""
        try:
            task_id = f"{task.book_abbrev}_{task.chapter:02d}_{task.verse:03d}"
            
            # Estimativas
            prompt_est = self._estimate_tokens(self._create_prompt_for_task(task))
            completion_est = self._estimate_tokens(json.dumps(task.result or {}))
            total_est = prompt_est + completion_est

            conn = sqlite3.connect(HISTORY_DB)
            cursor = conn.cursor()
            cursor.execute(
                """INSERT OR REPLACE INTO history 
                   (task_id, book, chapter, verse, prompt_tokens, completion_tokens, total_tokens) 
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (task_id, task.book_abbrev, task.chapter, task.verse, prompt_est, completion_est, total_est)
            )
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Erro ao salvar histórico: {e}", file=sys.stderr)

    def load_chapter_tasks(self, book_abbrev: str, chapter: int, force: bool = False) -> int:
        """Carrega todos os versículos de um capítulo para processamento."""
        book = self.books.get(book_abbrev.lower())
        if not book:
            raise ValueError(f"Livro não encontrado: {book_abbrev}")

        book_id = book["id"]
        book_number = self.id_to_book_number.get(book_id, book_id * 10)
        num_verses = book["verse"][chapter - 1]

        # Carrega textos da referência
        verses_text = {}
        try:
            conn = sqlite3.connect(REFERENCE_BIBLE)
            cursor = conn.cursor()
            cursor.execute(
                "SELECT verse, text FROM verses WHERE book_number = ? AND chapter = ? ORDER BY verse",
                (book_number, chapter),
            )
            for vnum, text in cursor.fetchall():
                verses_text[vnum] = text
            conn.close()
        except Exception as e:
            print(f"Erro ao carregar referência: {e}", file=sys.stderr)
            return 0

        # Cria tarefas
        for vnum in range(1, num_verses + 1):
            if vnum in verses_text:
                task_id = f"{book_abbrev.lower()}_{chapter:02d}_{vnum:03d}"
                status = "pending"
                if not force and self._is_processed(task_id):
                    status = "completed"

                task = VerseTask(
                    book_abbrev=book_abbrev.lower(),
                    chapter=chapter,
                    verse=vnum,
                    reference_text=verses_text[vnum],
                    status=status
                )
                self.tasks.append(task)

        self._save_state()
        return len(self.tasks)

    def get_next_task(
        self, client_id: str = "default", book_filter: Optional[str] = None
    ) -> Optional[Dict]:
        """Retorna a próxima tarefa pendente."""
        self._cleanup_expired_locks()

        for task in self.tasks:
            if task.status == "completed":
                continue

            task.is_locked()

            if task.status == "pending":
                if book_filter and task.book_abbrev != book_filter.lower():
                    continue

                task.acquire_lock(client_id)
                self.current_task = task
                self._save_state()

                prompt = self._create_prompt_for_task(task)

                return {
                    "task_id": f"{task.book_abbrev}_{task.chapter:02d}_{task.verse:03d}",
                    "prompt": prompt,
                    "reference_text": task.reference_text,
                    "book_abbrev": task.book_abbrev,
                    "chapter": task.chapter,
                    "verse": task.verse,
                    "client_id": client_id,
                    "lock_expires_at": task.lock_expires_at,
                }

        return None

    def _cleanup_expired_locks(self):
        """Libera locks expirados ou órfãos."""
        for task in self.tasks:
            if task.status == "processing":
                if not task.client_id:
                    task.status = "pending"
                else:
                    task.is_locked()
        self._save_state()

    def heartbeat(self, client_id: str, task_id: Optional[str] = None) -> bool:
        """Renova o lease de uma task."""
        if task_id:
            for task in self.tasks:
                if f"{task.book_abbrev}_{task.chapter:02d}_{task.verse:03d}" == task_id:
                    if task.client_id == client_id:
                        task.lock_expires_at = (
                            datetime.now() + timedelta(minutes=10)
                        ).isoformat()
                        self._save_state()
                        return True
        return False

    def release_task(self, client_id: str, task_id: str) -> bool:
        """Libera uma task de volta para o pool."""
        for task in self.tasks:
            if f"{task.book_abbrev}_{task.chapter:02d}_{task.verse:03d}" == task_id:
                if task.release_lock(client_id):
                    self._save_state()
                    return True
        return False

    def _create_prompt_for_task(self, task: VerseTask) -> str:
        """Cria um prompt minimalista e otimizado para economia de tokens."""
        book_name = self.books[task.book_abbrev]["name"]
        is_genealogy = task.book_abbrev in ["1cr", "2cr", "esd", "nee"]
        
        gen_tag = "[GENEALOGIA: 100% PRECISÃO NOMINAL]" if is_genealogy else ""
        
        prompt = f"""Processar {book_name} {task.chapter}:{task.verse} {gen_tag}
Ref: {task.reference_text}
Siga rigorosamente as diretrizes em scripts/GOLDEN_RULES.md."""
        return prompt

    def submit_result(self, task_id: str, result_json: str) -> bool:
        """Recebe o resultado do Cascade e atualiza o arquivo JSON."""
        # Encontra a tarefa
        task = None
        for t in self.tasks:
            if f"{t.book_abbrev}_{t.chapter:02d}_{t.verse:03d}" == task_id:
                task = t
                break

        if not task:
            print(f"Tarefa não encontrada: {task_id}", file=sys.stderr)
            return False

        try:
            # Parse do JSON
            result = json.loads(result_json)

            # Validação básica
            if not isinstance(result, dict) or "verseNumber" not in result:
                print("JSON inválido: estrutura incorreta", file=sys.stderr)
                return False

            # Atualiza a tarefa
            task.result = result
            task.status = "completed"
            
            # Salva no histórico
            self._mark_as_completed(task)

            # Salva no arquivo JSON
            self._update_json_file(task)

            # Salva estado
            self._save_state()

            print(f"Versículo {task.verse} atualizado com sucesso!", file=sys.stderr)
            return True

        except json.JSONDecodeError as e:
            print(f"Erro ao parsear JSON: {e}", file=sys.stderr)
            return False
        except Exception as e:
            print(f"Erro ao processar resultado: {e}", file=sys.stderr)
            return False

    def _update_json_file(self, task: VerseTask):
        """Atualiza o arquivo JSON da paráfraseada."""
        book_dir = PARAFRASEADAS_DIR / task.book_abbrev
        book_dir.mkdir(parents=True, exist_ok=True)

        json_file = book_dir / f"{task.chapter:02d}.json"

        # Carrega ou cria o arquivo
        if json_file.exists():
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = {
                "livro": self.books[task.book_abbrev]["name"],
                "capitulo": task.chapter,
                "contexto_historico": "",
                "bloco_tematico": "",
                "versiculos": {},
            }

        # Atualiza o versículo
        verse_str = str(task.verse)
        data["versiculos"][verse_str] = {
            "parafrase": task.result.get("parafrase", "") if task.result else "",
            "comentario": task.result.get("comentario", "") if task.result else "",
            "referencias": task.result.get("referencias", []) if task.result else [],
            "temas": task.result.get("temas", []) if task.result else [],
            "personagens": task.result.get("personagens", []) if task.result else [],
        }

        # Salva o arquivo
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def get_status(self) -> Dict:
        """Retorna o status atual do servidor com estatísticas de tokens."""
        total = len(self.tasks)
        pending = sum(1 for t in self.tasks if t.status == "pending")
        processing = sum(1 for t in self.tasks if t.status == "processing")
        completed = sum(1 for t in self.tasks if t.status == "completed")

        # Busca estatísticas de tokens no banco
        token_stats = {"total": 0, "prompt": 0, "completion": 0}
        try:
            conn = sqlite3.connect(HISTORY_DB)
            cursor = conn.cursor()
            cursor.execute("SELECT SUM(prompt_tokens), SUM(completion_tokens), SUM(total_tokens) FROM history")
            row = cursor.fetchone()
            if row and row[0] is not None:
                token_stats = {
                    "prompt": row[0],
                    "completion": row[1],
                    "total": row[2]
                }
            conn.close()
        except:
            pass

        return {
            "total_tasks": total,
            "pending": pending,
            "processing": processing,
            "completed": completed,
            "token_usage": token_stats,
            "current_task": f"{self.current_task.book_abbrev}_{self.current_task.chapter:02d}_{self.current_task.verse:03d}"
            if self.current_task
            else None,
        }


# Protocolo MCP JSON-RPC
class McpProtocolHandler:
    """Handler do protocolo MCP JSON-RPC."""

    def __init__(self):
        self.server = BibleMcpServer()

    def send_response(self, result: Any, id: Any = None):
        """Envia resposta JSON-RPC."""
        response = {"jsonrpc": "2.0", "result": result, "id": id}
        print(json.dumps(response, ensure_ascii=False), flush=True)

    def send_tool_response(self, text: str, id: Any = None):
        """Envia resposta de tool call no formato MCP (content array)."""
        result = {"content": [{"type": "text", "text": text}]}
        self.send_response(result, id)

    def send_error(self, code: int, message: str, id: Any = None):
        """Envia erro JSON-RPC."""
        response = {
            "jsonrpc": "2.0",
            "error": {"code": code, "message": message},
            "id": id,
        }
        print(json.dumps(response), flush=True)

    def handle_request(self, request: Dict):
        """Processa uma requisição JSON-RPC."""
        method = request.get("method")
        params = request.get("params", {})
        request_id = request.get("id")

        try:
            if method == "initialize":
                self.send_response(
                    {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {"listChanged": True}},
                        "serverInfo": {"name": "bible-paraphraser", "version": "1.0.0"},
                    },
                    request_id,
                )

            elif method == "tools/list":
                self.send_response(
                    {
                        "tools": [
                            {
                                "name": "load_chapter",
                                "description": "Carrega um capítulo para processamento",
                                "inputSchema": {
                                    "type": "object",
                                    "properties": {
                                        "book": {
                                            "type": "string",
                                            "description": "Abreviação do livro",
                                        },
                                        "chapter": {
                                            "type": "integer",
                                            "description": "Número do capítulo",
                                        },
                                        "force": {
                                            "type": "boolean",
                                            "description": "Forçar reprocessamento mesmo se já estiver no histórico",
                                            "default": False
                                        },
                                    },
                                    "required": ["book", "chapter"],
                                },
                            },
                            {
                                "name": "get_next_task",
                                "description": "Obtém a próxima tarefa pendente",
                                "inputSchema": {
                                    "type": "object",
                                    "properties": {
                                        "client_id": {
                                            "type": "string",
                                            "description": "ID único do cliente/IA",
                                        },
                                        "book": {
                                            "type": "string",
                                            "description": "Filtro por livro (opcional)",
                                        },
                                    },
                                },
                            },
                            {
                                "name": "heartbeat",
                                "description": "Renova o lease de uma tarefa",
                                "inputSchema": {
                                    "type": "object",
                                    "properties": {
                                        "client_id": {"type": "string"},
                                        "task_id": {"type": "string"},
                                    },
                                    "required": ["client_id", "task_id"],
                                },
                            },
                            {
                                "name": "release_task",
                                "description": "Libera uma tarefa de volta ao pool",
                                "inputSchema": {
                                    "type": "object",
                                    "properties": {
                                        "client_id": {"type": "string"},
                                        "task_id": {"type": "string"},
                                    },
                                    "required": ["client_id", "task_id"],
                                },
                            },
                            {
                                "name": "submit_result",
                                "description": "Submete o resultado de uma tarefa",
                                "inputSchema": {
                                    "type": "object",
                                    "properties": {
                                        "task_id": {
                                            "type": "string",
                                            "description": "ID da tarefa",
                                        },
                                        "result": {
                                            "type": "object",
                                            "description": "JSON com o resultado",
                                        },
                                    },
                                    "required": ["task_id", "result"],
                                },
                            },
                            {
                                "name": "get_status",
                                "description": "Obtém o status do servidor",
                                "inputSchema": {"type": "object", "properties": {}},
                            },
                        ]
                    },
                    request_id,
                )

            elif method == "tools/call":
                tool_name = params.get("name")
                arguments = params.get("arguments", {})

                if tool_name == "load_chapter":
                    count = self.server.load_chapter_tasks(
                        arguments["book"], 
                        arguments["chapter"],
                        force=arguments.get("force", False)
                    )
                    self.send_tool_response(
                        f"Carregadas {count} tarefas para {arguments['book']} {arguments['chapter']}",
                        request_id,
                    )

                elif tool_name == "get_next_task":
                    client_id = arguments.get("client_id", "default")
                    book_filter = arguments.get("book")
                    task = self.server.get_next_task(client_id, book_filter)
                    if task:
                        self.send_tool_response(
                            json.dumps(task, ensure_ascii=False), request_id
                        )
                    else:
                        self.send_tool_response("Nenhuma tarefa pendente", request_id)

                elif tool_name == "submit_result":
                    result_json = json.dumps(arguments["result"])
                    success = self.server.submit_result(
                        arguments["task_id"], result_json
                    )
                    msg = (
                        "Resultado submetido com sucesso!"
                        if success
                        else "Erro ao submeter resultado"
                    )
                    self.send_tool_response(msg, request_id)

                elif tool_name == "get_status":
                    self.server._cleanup_expired_locks()
                    status = self.server.get_status()
                    self.send_tool_response(
                        json.dumps(status, ensure_ascii=False), request_id
                    )

                elif tool_name == "heartbeat":
                    client_id = arguments.get("client_id")
                    task_id = arguments.get("task_id")
                    success = self.server.heartbeat(client_id, task_id)
                    self.send_tool_response(
                        json.dumps({"success": success}), request_id
                    )

                elif tool_name == "release_task":
                    client_id = arguments.get("client_id")
                    task_id = arguments.get("task_id")
                    success = self.server.release_task(client_id, task_id)
                    self.send_tool_response(
                        json.dumps({"success": success}), request_id
                    )

                else:
                    self.send_error(
                        -32601, f"Ferramenta não encontrada: {tool_name}", request_id
                    )

            else:
                self.send_error(-32601, f"Método não encontrado: {method}", request_id)

        except Exception as e:
            self.send_error(-32603, f"Erro interno: {str(e)}", request_id)


def main():
    """Função principal do servidor MCP."""
    handler = McpProtocolHandler()

    # Loop de processamento (aguarda requisições do editor)
    for line in sys.stdin:
        if not line.strip():
            continue

        try:
            request = json.loads(line)
            handler.handle_request(request)
        except json.JSONDecodeError:
            print(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "error": {"code": -32700, "message": "Parse error"},
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
