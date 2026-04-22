#!/usr/bin/env python3
"""
MCP Server para gerenciamento de paráfrases bíblicas.
Este servidor atua como intermediário entre o Cascade e os arquivos JSON.
"""

import json
import sqlite3
import asyncio
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from datetime import datetime
import sys

# Configuração
REFERENCE_BIBLE = Path("/projetos/app-webs/biblia-parafraseada-febe-gemini/frontend/public/assets/biblias/ARAi.sqlite")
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
    status: str = "pending"  # pending, processing, completed
    created_at: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now().isoformat()

class BibleMcpServer:
    """
    MCP Server para gerenciamento de paráfrases bíblicas.
    
    Funcionalidades:
    1. Gerencia fila de tarefas de versículos
    2. Fornece prompts para o Cascade
    3. Recebe respostas do Cascade
    4. Atualiza arquivos JSON
    """
    
    def __init__(self, client_id: Optional[str] = None):
        self.client_id = client_id or "default"
        self.tasks: List[VerseTask] = []
        self.current_task: Optional[VerseTask] = None
        self.state_file = Path(f"/tmp/mcp_server_state_{self.client_id}.json")
        
        self._init_history_db()
        self._load_state()
        
        # Carrega dados dos livros
        with open(LIVROS_JSON, 'r', encoding='utf-8') as f:
            self.books = {b["abbrev"].lower(): b for b in json.load(f)["books"]}
        
        # Mapeamento ID -> book_number
        self.id_to_book_number = {
            1: 10, 2: 20, 3: 30, 4: 40, 5: 50, 6: 60, 7: 70, 8: 80,
            9: 90, 10: 100, 11: 110, 12: 120, 13: 130, 14: 140, 15: 150,
            16: 160, 17: 190, 18: 220, 19: 230, 20: 240, 21: 250, 22: 260,
            23: 290, 24: 300, 25: 310, 26: 330, 27: 340, 28: 350, 29: 360,
            30: 370, 31: 380, 32: 390, 33: 400, 34: 410, 35: 420, 36: 430,
            37: 440, 38: 450, 39: 460, 40: 470, 41: 480, 42: 490, 43: 500,
            44: 510, 45: 520, 46: 530, 47: 540, 48: 550, 49: 560, 50: 570,
            51: 580, 52: 590, 53: 600, 54: 610, 55: 620, 56: 630, 57: 640,
            58: 650, 59: 660, 60: 670, 61: 680, 62: 690, 63: 700, 64: 710,
            65: 720, 66: 730
        }
    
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
            print(f"Erro ao inicializar histórico: {e}")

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
            print(f"Erro ao salvar histórico: {e}")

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
                (book_number, chapter)
            )
            for vnum, text in cursor.fetchall():
                verses_text[vnum] = text
            conn.close()
        except Exception as e:
            print(f"Erro ao carregar referência: {e}")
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
    
    def _load_state(self):
        """Carrega o estado do servidor de arquivo."""
        if self.state_file.exists():
            try:
                with open(self.state_file, 'r', encoding='utf-8') as f:
                    state = json.load(f)
                    # Reconstrói as tarefas
                    self.tasks = []
                    for task_data in state.get('tasks', []):
                        task = VerseTask(**task_data)
                        self.tasks.append(task)
            except Exception as e:
                print(f"Aviso: Não foi possível carregar estado: {e}")
                self.tasks = []
    
    def _save_state(self):
        """Salva o estado do servidor em arquivo."""
        try:
            state = {
                'client_id': self.client_id,
                'tasks': [asdict(task) for task in self.tasks],
                'current_task': asdict(self.current_task) if self.current_task else None
            }
            with open(self.state_file, 'w', encoding='utf-8') as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Aviso: Não foi possível salvar estado: {e}")
    
    def get_next_task(self) -> Optional[Dict]:
        """Retorna a próxima tarefa pendente."""
        for task in self.tasks:
            if task.status == "pending":
                self.current_task = task
                task.status = "processing"
                
                # Prepara o prompt para o Cascade
                prompt = self._create_prompt_for_task(task)
                
                return {
                    "task_id": f"{task.book_abbrev}_{task.chapter:02d}_{task.verse:03d}",
                    "prompt": prompt,
                    "reference_text": task.reference_text
                }
        
        return None
    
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
            print(f"Tarefa não encontrada: {task_id}")
            return False
        
        try:
            # Parse do JSON
            result = json.loads(result_json)
            
            # Validação básica
            if not isinstance(result, dict) or "verseNumber" not in result:
                print("JSON inválido: estrutura incorreta")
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
            
            print(f"Versículo {task.verse} atualizado com sucesso!")
            return True
            
        except json.JSONDecodeError as e:
            print(f"Erro ao parsear JSON: {e}")
            return False
        except Exception as e:
            print(f"Erro ao processar resultado: {e}")
            return False
    
    def _update_json_file(self, task: VerseTask):
        """Atualiza o arquivo JSON da paráfraseada."""
        book_dir = PARAFRASEADAS_DIR / task.book_abbrev
        book_dir.mkdir(parents=True, exist_ok=True)
        
        json_file = book_dir / f"{task.chapter:02d}.json"
        
        # Carrega ou cria o arquivo
        if json_file.exists():
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        else:
            data = {
                "livro": self.books[task.book_abbrev]["name"],
                "capitulo": task.chapter,
                "contexto_historico": "",
                "bloco_tematico": "",
                "versiculos": {}
            }
        
        # Atualiza o versículo
        verse_str = str(task.verse)
        data["versiculos"][verse_str] = {
            "parafrase": task.result.get("parafrase", "") if task.result else "",
            "comentario": task.result.get("comentario", "") if task.result else "",
            "referencias": task.result.get("referencias", []) if task.result else [],
            "temas": task.result.get("temas", []) if task.result else [],
            "personagens": task.result.get("personagens", []) if task.result else []
        }
        
        # Salva o arquivo
        with open(json_file, 'w', encoding='utf-8') as f:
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
            "current_task": f"{self.current_task.book_abbrev}_{self.current_task.chapter:02d}_{self.current_task.verse:03d}" if self.current_task else None
        }
    
    def reset_task(self, task_id: str) -> bool:
        """Reinicia uma tarefa para processamento."""
        for task in self.tasks:
            if f"{task.book_abbrev}_{task.chapter:02d}_{task.verse:03d}" == task_id:
                task.status = "pending"
                task.result = None
                return True
        return False


# Interface de linha de comando para o MCP Server
def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="MCP Server para paráfrases bíblicas")
    parser.add_argument("command", choices=["load", "next", "submit", "status", "reset"],
                       help="Comando a executar")
    parser.add_argument("--book", "-b", help="Abreviação do livro")
    parser.add_argument("--chapter", "-c", type=int, help="Número do capítulo")
    parser.add_argument("--force", "-f", action="store_true", help="Forçar reprocessamento")
    parser.add_argument("--task-id", "-t", help="ID da tarefa")
    parser.add_argument("--result", "-r", help="Arquivo com resultado JSON")
    parser.add_argument("--client-id", help="Identificador único para a IA (para uso paralelo)")
    
    args = parser.parse_args()
    
    server = BibleMcpServer(client_id=args.client_id)
    
    if args.command == "load":
        if not args.book or not args.chapter:
            print("Erro: --book e --chapter são obrigatórios para 'load'")
            return
        
        count = server.load_chapter_tasks(args.book, args.chapter, force=args.force)
        print(f"Carregadas {count} tarefas para {args.book} {args.chapter}")
    
    elif args.command == "next":
        task = server.get_next_task()
        if task:
            print(f"\n=== PRÓXIMA TAREFA ===")
            print(f"Task ID: {task['task_id']}")
            print(f"\n{task['prompt']}")
            print(f"\nPara submeter o resultado:")
            print(f"python scripts/mcp_server.py submit --task-id {task['task_id']} --result arquivo.json")
        else:
            print("Nenhuma tarefa pendente")
    
    elif args.command == "submit":
        if not args.task_id or not args.result:
            print("Erro: --task-id e --result são obrigatórios para 'submit'")
            return
        
        with open(args.result, 'r', encoding='utf-8') as f:
            result_json = f.read()
        
        success = server.submit_result(args.task_id, result_json)
        if success:
            print("Resultado submetido com sucesso!")
        else:
            print("Erro ao submeter resultado")
    
    elif args.command == "status":
        status = server.get_status()
        print(f"\n=== STATUS DO SERVIDOR ===")
        print(f"Total de tarefas: {status['total_tasks']}")
        print(f"Pendentes: {status['pending']}")
        print(f"Processando: {status['processing']}")
        print(f"Completadas: {status['completed']}")
        
        usage = status['token_usage']
        print(f"\n=== CONSUMO DE TOKENS ===")
        print(f"Prompt (est.):     {usage['prompt']:,}")
        print(f"Completion (est.): {usage['completion']:,}")
        print(f"Total (est.):      {usage['total']:,}")
        
        if status['current_task']:
            print(f"\nTarefa atual: {status['current_task']}")
    
    elif args.command == "reset":
        if not args.task_id:
            print("Erro: --task-id é obrigatório para 'reset'")
            return
        
        success = server.reset_task(args.task_id)
        if success:
            print("Tarefa reiniciada com sucesso!")
        else:
            print("Tarefa não encontrada")


if __name__ == "__main__":
    main()
