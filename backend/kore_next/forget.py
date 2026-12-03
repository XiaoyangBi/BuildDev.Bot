"""Preview, erase and verify local memory without storing the search expression."""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import tempfile
import time
from collections import Counter
from contextlib import ExitStack, closing

from .memory_profile import JOURNALS, PROFILE_FILES


PENDING = "privacy.pending_files"
FILTER = "privacy.source_filter"
MARK = "…"
COMMAND = re.compile(r"^(?:/forget\b|(?:请你?\s*)?(?:帮我\s*)?(?:彻底)?(?:忘掉|忘记|遗忘)|(?:please\s+)?forget\b(?:\s+about\b)?)\s*[：:]?\s*(.*?)\s*$", re.I | re.S)


def requested_text(message):
    match = COMMAND.fullmatch(message.strip())
    if not match:
        return None
    target = match[1].strip(" 「」“”\"")
    return "" if target.rstrip("。.!！").casefold() in {"这件事","这件事情","这条记忆","这个","刚才那件事","it","this","that","this fact"} else target


def terms_from(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 12:
        raise ValueError("请填写要遗忘的原文、名称或其他写法，每行一项，最多 12 项。")
    if any(not isinstance(x,str) or not 1 <= len(x.strip()) <= 2000 or not any(c.isalnum() for c in x) for x in value):
        raise ValueError("每项需要包含文字或数字，且不超过 2000 字。")
    return sorted({x.strip() for x in value}, key=lambda s:(-len(s),s))


def packed(value):
    return json.dumps(value,ensure_ascii=False,separators=(",",":"),sort_keys=True)


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def update_filter(state, terms):
    state = dict(state or {})
    key = bytes.fromhex(state.setdefault("salt",secrets.token_hex(16)))
    groups = state.setdefault("lengths",{})
    for term in terms:
        term=term.casefold()
        digest=hashlib.blake2b(term.encode(),key=key,digest_size=16).hexdigest()
        group=groups.setdefault(str(len(term)),[])
        if digest not in group:
            group.append(digest)
    return state


def source_blocked(state, text):
    """Keep an automatic import from restoring an erased phrase. No plaintext deny list."""
    if not state:
        return False
    text=text.casefold()
    key=bytes.fromhex(state["salt"])
    for length, digests in state["lengths"].items():
        n=int(length)
        wanted=set(digests)
        for i in range(len(text)-n+1):
            if hashlib.blake2b(text[i:i+n].encode(),key=key,digest_size=16).hexdigest() in wanted:
                return True
    return False


class Changes:
    def __init__(self):
        self.sql=[]
        self.files={}
        self.counts=Counter()
        self.examples=[]
        self.memory_ids=set()
        self.run_ids=set()
        self.message_refs=set()

    def change(self, category, sql, args, old):
        self.sql.append((sql,tuple(args),fingerprint(packed(old))))
        self.counts[category]+=1

    def signature(self):
        return fingerprint(packed([self.sql,self.files,dict(self.counts)]))


# Only application-owned content. Never rewrite credentials, permission rules,
# executable skills, attachment files, or operational identifiers.
FIELDS = {
    "conversations": ("chat",("title",)),
    "messages": ("chat",("content","reasoning","tool_calls_json")),
    "runs": ("runs",("user_message","error")),
    "run_questions": ("runs",("question","answer")),
    "run_steers": ("runs",("content",)),
    "background_calls": ("runs",("arguments","output")),
    "session_deliveries": ("discover",("context_json","display")),
    "discover_updates": ("discover",("payload",)),
    "memory_recall_feedback": ("runs",("note",)),
    "tasks": ("projects",("data_json",)),
    "project_goals": ("projects",("data_json",)),
    "automations": ("projects",("data_json",)),
    "proactive_goals": ("projects",("data_json",)),
    "proactive_observations": ("projects",("data_json",)),
    "proactive_decisions": ("projects",("data_json","reason")),
    "skill_candidates": ("projects",("data_json",)),
}
DERIVED = {"events","checkpoints","evidence"}
KEYS = {"chat.identity","profile.source_reads","core_memory_entries","news/sources","computer_latest_observation"}
PREFIXES = ("conversation_summary:","relationship/","news/cache/","news/less/","discover/read/")
STRUCTURAL = {"id","status","role","kind","type","source_type","scope","scope_key","model","version","mode",
              "action","operator","comparator","timezone","cron_expr","source_hash","status_before","revision"}


class Sweep:
    def __init__(self, terms):
        self.pattern=re.compile("|".join(re.escape(t) for t in terms),re.I)

    def hit(self, value):
        return isinstance(value,str) and bool(self.pattern.search(value))

    def clean(self, value):
        if isinstance(value,str):
            return self.pattern.sub(MARK,value)
        if isinstance(value,list):
            return [self.clean(x) for x in value]
        if isinstance(value,dict):
            return {k:(v if k in STRUCTURAL or k.endswith(("_id","_at","_hash")) else self.clean(v)) for k,v in value.items()}
        return value

    def contains(self, value):
        return self.clean(value)!=value

    def record_matches(self, item):
        return any(self.hit(item.get(k)) for k in ("title","summary","content","core_key","archive_reason","quarantine_reason")) or (
            isinstance(item.get("source_ref"),str) and item["source_ref"].startswith(("http://","https://")) and self.hit(item["source_ref"]))

    def fact_matches(self, fact):
        return (self.hit(fact["text"]) or self.hit(fact["change"]) or
                any(url.startswith(("http://","https://")) and self.hit(url)
                    for url in (fact["ref"],fact["source"].removeprefix("found at "))))

    def scan(self, db, memory=None, workspace=None, current=None):
        plan=Changes()
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        def rows(table):
            return db.execute(f'SELECT rowid AS _rid,* FROM "{table}" ORDER BY rowid') if table in tables else ()
        def remove(table,row,category):
            plan.change(category,f'DELETE FROM "{table}" WHERE rowid=?',(row["_rid"],),dict(row))
        def edit(table,row,category,values):
            if values:
                sql=", ".join(f'"{key}"=?' for key in values)
                plan.change(category,f'UPDATE "{table}" SET {sql} WHERE rowid=?',(*values.values(),row["_rid"]),dict(row))

        affected_runs=set(current.run_ids) if current else set()
        chats=set()
        refs=set()
        linked_refs=set(current.message_refs) if current else set()
        retired_sources=set()
        disk_memories = {}
        if memory:
            for path in sorted(memory.store.directory.glob("*.md")):
                if re.fullmatch(r"[0-9a-f]{32}",path.stem):
                    disk_memories[path.stem] = memory.store.read(path)
        # An extracted memory may paraphrase its source. Follow its recorded
        # provenance, but never interpret an arbitrary word as a chat or run ID.
        for item in [*disk_memories.values(),*(json.loads(row["data_json"]) for row in rows("memories"))]:
            if self.record_matches(item):
                if item.get("source_ref"):
                    linked_refs.add(item["source_ref"])
        if memory:
            for fact in memory.profile.all_facts():
                if self.fact_matches(fact):
                    linked_refs.add(fact["ref"])
                    if fact["source"].startswith("found at ") and fact["ref"].startswith("https://"):
                        retired_sources.add(fact["ref"])
        for row in rows("runs"):
            if self.hit(row["user_message"]) or row["id"] in linked_refs or row["id"] in affected_runs:
                affected_runs.add(row["id"])
                chats.add(row["conversation_id"])
        legacy_chats=set()
        linked_messages=set()
        for row in rows("messages"):
            chat=row["conversation_id"]
            ref=f"chat:{chat}#{row['id']}"
            if row["role"]=="user":
                legacy_chats.discard(chat)
            if ref in linked_refs or any(self.hit(row[c]) for c in ("content","reasoning") if c in row.keys()) or self.contains(json.loads(row["tool_calls_json"] or "[]")):
                chats.add(chat)
                refs.add(ref)
                if "run_id" in row.keys() and row["run_id"]:
                    affected_runs.add(row["run_id"])
                elif row["role"]=="user":
                    legacy_chats.add(chat)
            if (ref in linked_refs and not self.hit(row["content"])) or (chat in legacy_chats and row["role"]!="user"):
                linked_messages.add(row["id"])
        refs.update(affected_runs)
        plan.run_ids.update(affected_runs)
        plan.message_refs.update(refs)
        core_keys=set()
        memory_ids=set()
        for table in ("memories","wiki_entries"):
            items=[(r,json.loads(r["data_json"])) for r in rows(table)]
            versions=[m for _,m in items]
            if table=="memories":
                versions.extend(disk_memories.values())
            known=current.memory_ids if current and table=="memories" else set()
            families={m.get("lineage_id") or m["id"] for m in versions if m["id"] in known or self.record_matches(m) or m.get("source_ref") in refs}
            selected={m["id"] for m in versions if (m.get("lineage_id") or m["id"]) in families}
            if table=="memories":
                memory_ids.update(selected)
                core_keys.update(m["core_key"] for m in versions if m["id"] in selected and m.get("core_key"))
            for row,m in items:
                if m["id"] not in selected:
                    continue
                remove(table,row,"memory" if table=="memories" else "projects")
        for table,(category,fields) in FIELDS.items():
            for row in rows(table):
                from_run = "run_id" in row.keys() and row["run_id"] in affected_runs
                if table=="messages" and (row["id"] in linked_messages or (from_run and
                        (row["role"] in {"assistant","tool"} or row["run_id"] in linked_refs and not self.hit(row["content"])))):
                    remove(table,row,category)
                    continue
                values={}
                for col in fields:
                    if col not in row.keys() or not row[col]:
                        continue
                    old=row[col]
                    if col.endswith("_json") or col=="payload":
                        obj=json.loads(old)
                        if self.contains(obj):
                            values[col]=packed(self.clean(obj))
                    elif self.hit(old):
                        values[col]=self.clean(old)
                        if table=="messages" and col=="content" and len(plan.examples)<3:
                            where=self.pattern.search(old)
                            plan.examples.append(old[max(0,where.start()-18):min(where.start()+100,where.end()+18)])
                if table=="runs" and row["id"] in linked_refs and not self.hit(row["user_message"]):
                    values["user_message"]=MARK
                if table in {"automations","proactive_goals"} and "data_json" in values and row["status"]=="active":
                    job=json.loads(values["data_json"])
                    job["status"]="paused"
                    values.update(status="paused",data_json=packed(job))
                    if table=="automations":
                        values["next_run_at"]=None
                    plan.counts["schedules"]+=1
                edit(table,row,category,values)
        for table in sorted(DERIVED|{"approvals"}):
            for row in rows(table):
                if ("run_id" in row.keys() and row["run_id"] in affected_runs) or self.contains(json.loads(row["data_json"])):
                    remove(table,row,"runs")
        for row in rows("github_watch"):
            if any(self.hit(row[c]) for c in ("repo","card","error")):
                remove("github_watch",row,"discover")

        for row in rows("kv"):
            key=row["key"]
            if key not in KEYS and not key.startswith(PREFIXES):
                continue
            obj=json.loads(row["value_json"])
            if key.startswith("conversation_summary:") and key.partition(":")[2] in chats:
                remove("kv",row,"runs")
                continue
            if key=="core_memory_entries":
                fresh={k:v for k,v in obj.items() if k not in core_keys and not self.hit(k) and not self.contains(v)}
            elif key=="profile.source_reads":
                fresh={k:({"status":"excluded"} if self.contains(v) or k in retired_sources else v)
                       for k,v in obj.items() if not self.hit(k)}
            elif key.startswith("news/cache/") and isinstance(obj,dict):
                fresh=self.clean({**obj,"items":[i for i in obj.get("items",[]) if not self.contains(i)]})
            elif key=="news/sources":
                domains={"github":"https://github.com/","stack":"https://stackoverflow.com/users/"}
                fresh={k:("" if self.hit(v) or k in domains and v and self.hit(domains[k]+v) else v) for k,v in obj.items()}
            elif (key.startswith("discover/read/") and self.hit(key[len("discover/read/"):])) or self.contains(obj):
                remove("kv",row,"discover" if key.startswith(("relationship/","news/","discover/")) else "memory")
                continue
            else:
                continue
            if fresh!=obj:
                edit("kv",row,"memory" if key in {"core_memory_entries","profile.source_reads"} else "discover",{"value_json":packed(fresh)})
        if memory is not None:
            for row in rows("project_goals"):
                goal_id=row["id"]
                if not workspace or not re.fullmatch(r"[a-f0-9]{32}",goal_id):
                    continue
                for name in ("goal.md","notes.md","executions.json"):
                    path=workspace/"goals"/goal_id/name
                    if not path.exists():
                        continue
                    if path.resolve()!=workspace.resolve()/"goals"/goal_id/name:
                        raise ValueError("不支持的任务投影路径")
                    original=path.read_text(encoding="utf-8")
                    if name=="executions.json":
                        data=json.loads(original)
                        clean=self.clean(data)
                        fresh=json.dumps(clean,ensure_ascii=False,indent=2)+"\n" if clean!=data else original
                    else:
                        fresh=self.clean(original)
                    if fresh!=original:
                        plan.files["@goal/"+goal_id+"/"+name]=fresh
                        plan.counts["files"]+=1
            for memory_id in disk_memories:
                if memory_id in memory_ids:
                    plan.files[memory_id+".md"]=None
                    plan.counts["files"]+=1
            for name in (*PROFILE_FILES,*JOURNALS):
                path=memory.profile.directory/(name+".md")
                if not path.exists():
                    continue
                if path.is_symlink() or not path.resolve().is_relative_to(memory.store.directory.resolve()):
                    raise ValueError("不支持的档案文件路径")
                original=path.read_text(encoding="utf-8")
                lines=[]
                for line in original.splitlines(keepends=True):
                    fact=memory.profile._parse_fact(line)
                    if fact:
                        if self.fact_matches(fact) or fact["ref"] in refs:
                            continue
                        lines.append(line)
                    else:
                        lines.append(self.clean(line))
                content="".join(lines)
                if content!=original:
                    plan.files["profile/"+path.name]=content
                    plan.counts["files"]+=1
            for name in ("CORE.md","profile/one-pager.md"):
                path=memory.store.directory/name
                if path.is_symlink() or not path.resolve().is_relative_to(memory.store.directory.resolve()):
                    raise ValueError("不支持的记忆文件路径")
                # Headers/formatting can contain the user's term as ordinary schema words.
                if path.exists() and any(self.hit(line) for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("- ")):
                    plan.counts["derived_files"]+=1
        for table in ("memory_vectors","memories_fts"):
            for row in rows(table):
                if row["id"] in memory_ids or (table=="memories_fts" and any(self.hit(row[c]) for c in ("title","summary","content"))):
                    remove(table,row,"index")
        plan.memory_ids.update(memory_ids)
        return plan


class ForgetStore:
    def __init__(self, memory, workspace):
        self.memory=memory
        self.workspace=workspace
        self.path=memory.db.path
        self.tickets={}
        self.repair_required=False

    def databases(self):
        root=self.path.parent.resolve()/"memory"
        if self.memory.store.directory.resolve()!=root or self.memory.profile.directory.resolve()!=root/"profile":
            raise ValueError("不能通过重定向目录清理记忆。")
        backups=sorted(self.path.parent.glob(self.path.stem+".backup-v*-*.db"))
        paths=[self.path,*backups]
        if any(p.is_symlink() or p.resolve().parent!=self.path.parent.resolve() for p in paths):
            raise ValueError("检测到无法安全核对的数据库路径")
        return paths

    @staticmethod
    def connect(path, write):
        conn=sqlite3.connect(path.resolve().as_uri()+("?mode=rw" if write else "?mode=ro"),uri=True,timeout=2)
        conn.row_factory=sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        if write:
            conn.execute("PRAGMA secure_delete=ON")
        return conn

    def plans(self, stack, sweep, write):
        result=[]
        for path in self.databases():
            conn=stack.enter_context(closing(self.connect(path,write)))
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            result.append((path,conn,sweep.scan(conn,self.memory if path==self.path else None,self.workspace,
                                                result[0][2] if result else None)))
        return result

    @staticmethod
    def describe(plans):
        counts=Counter(plans[0][2].counts)
        counts["backups"]=sum(bool(p.counts) for _,_,p in plans[1:])
        return {k:v for k,v in counts.items() if v}

    @staticmethod
    def signature(terms, plans):
        return fingerprint(packed([terms,[(path.name,p.signature()) for path,_,p in plans]]))

    def preview(self,value):
        terms=terms_from(value)
        with ExitStack() as stack:
            plans=self.plans(stack,Sweep(terms),False)
            counts=self.describe(plans)
            signature=self.signature(terms,plans)
        token=secrets.token_urlsafe(24)
        self.tickets={k:v for k,v in self.tickets.items() if v[0]>time.monotonic()}
        if len(self.tickets)>=64:
            self.tickets.pop(next(iter(self.tickets)))
        self.tickets[token]=(time.monotonic()+600,signature,fingerprint(token+packed(terms)),None)
        return {"token":token,"counts":counts,"examples":plans[0][2].examples}

    def finish_files(self):
        with closing(self.connect(self.path,True)) as db:
            pending=db.execute("SELECT value_json FROM kv WHERE key=?",(PENDING,)).fetchone()
            if not pending:
                self.repair_required=False
                return
            self.repair_required=True
            root=self.memory.store.directory
            if root.resolve()!=self.path.parent.resolve()/"memory" or self.memory.profile.directory.resolve()!=root.resolve()/"profile":
                raise ValueError("无法安全完成重定向目录中的清理。")
            safe_profile={"profile/"+n+".md" for n in (*PROFILE_FILES,*JOURNALS)}
            journal=json.loads(pending[0])
            for backup in journal.get("backups",[]):
                path=next((p for p in self.databases()[1:] if p.name==backup["name"]),None)
                if path is None:
                    raise ValueError("缺少待复核的本机迁移备份")
                with closing(self.connect(path,True)) as copy:
                    copy.execute("BEGIN IMMEDIATE")
                    done=copy.execute("SELECT value_json FROM kv WHERE key='privacy.last_erase'").fetchone()
                    if done and done[0]==packed(journal["operation"]):
                        continue
                    self.replay_backup(copy,backup,journal["operation"])
                    copy.commit()
            for name,content in journal["files"].items():
                goal=re.fullmatch(r"@goal/([a-f0-9]{32})/(goal\.md|notes\.md|executions\.json)",name)
                if goal and isinstance(content,str):
                    target=self.workspace/"goals"/goal[1]/goal[2]
                    if target.resolve()!=self.workspace.resolve()/"goals"/goal[1]/goal[2]:
                        raise ValueError("无法安全完成任务投影清理")
                    temp=tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=target.parent,delete=False)
                    try:
                        with temp:
                            temp.write(content)
                        os.replace(temp.name,target)
                    finally:
                        if os.path.exists(temp.name):
                            os.unlink(temp.name)
                    continue
                path=root/name
                if root.is_symlink() or path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                    raise ValueError("无法安全完成记忆清理")
                if content is None and re.fullmatch(r"[a-f0-9]{32}\.md",name):
                    path.unlink(missing_ok=True)
                elif name in safe_profile and isinstance(content,str):
                    self.memory.profile._atomic_write(path,content)
                else:
                    raise ValueError("无效的档案清理清单")
            core=db.execute("SELECT value_json FROM kv WHERE key='core_memory_entries'").fetchone()
            self.memory.store.write_core(json.loads(core[0]) if core else {})
            self.memory.profile._rebuild_one_pager()
            db.execute("DELETE FROM kv WHERE key=?",(PENDING,))
            db.commit()
            self.repair_required=False

    @staticmethod
    def replay_backup(db,backup,operation):
        allowed={**{t:set(fields) for t,(_,fields) in FIELDS.items()},"kv":{"value_json"}}
        for t in ("automations","proactive_goals"):
            allowed[t].add("status")
        allowed["automations"].add("next_run_at")
        removable=set(FIELDS)|DERIVED|{"memories","wiki_entries","memories_fts","memory_vectors","github_watch","kv","approvals"}
        # Only replay the fixed DML produced by Sweep. Validate before touching
        # any backup because this journal survives a process restart.
        for sql,args,old in backup["sql"]:
            deletion=re.fullmatch(r'DELETE FROM "(\w+)" WHERE rowid=\?',sql)
            update=re.fullmatch(r'UPDATE "(\w+)" SET ("[\w]+"=\?(?:, "[\w]+"=\?)*) WHERE rowid=\?',sql)
            if deletion and deletion[1] in removable:
                table=deletion[1]
            elif update and set(re.findall(r'"(\w+)"',update[2]))<=allowed.get(update[1],set()):
                table=update[1]
            else:
                raise ValueError("无法校验备份清理操作")
            row=db.execute(f'SELECT rowid AS _rid,* FROM "{table}" WHERE rowid=?',(args[-1],)).fetchone()
            if row and fingerprint(packed(dict(row)))!=old:
                raise ValueError("备份内容发生变化，无法重放清理")
        for sql,args,_ in backup["sql"]:
            db.execute(sql,args)
        ForgetStore.rebuild_search(db,backup["chat"])
        db.execute("INSERT OR REPLACE INTO kv VALUES(?,?)",(FILTER,packed(backup["filter"])))
        db.execute("INSERT OR REPLACE INTO kv VALUES('privacy.last_erase',?)",(packed(operation),))

    @staticmethod
    def rebuild_search(db,changed):
        if changed and db.execute("SELECT 1 FROM sqlite_master WHERE name='messages_fts'").fetchone():
            db.execute("INSERT INTO messages_fts(messages_fts) VALUES('rebuild')")
            db.execute("INSERT INTO messages_fts(messages_fts,rank) VALUES('integrity-check',1)")

    def confirm(self,value,token):
        terms=terms_from(value)
        ticket=self.tickets.get(token) if isinstance(token,str) else None
        if not ticket or ticket[0]<time.monotonic() or fingerprint(token+packed(terms))!=ticket[2]:
            raise ValueError("预览已过期，请重新预览。")
        sweep=Sweep(terms)
        self.finish_files()
        if ticket[3] is not None:
            return self.verify(sweep,ticket[3])
        with ExitStack() as stack:
            plans=self.plans(stack,sweep,True)
            if self.signature(terms,plans)!=ticket[1]:
                raise ValueError("匹配内容已变化，请重新预览后确认。")
            counts=self.describe(plans)
            if not counts:
                raise ValueError("没有匹配的记录。")
            journal={"operation":secrets.token_hex(16),"files":plans[0][2].files,"backups":[]}
            for path,db,plan in plans[1:]:
                if plan.counts:
                    stored=db.execute("SELECT value_json FROM kv WHERE key=?",(FILTER,)).fetchone()
                    journal["backups"].append({"name":path.name,"sql":plan.sql,"chat":bool(plan.counts["chat"]),
                        "filter":update_filter(json.loads(stored[0]) if stored else {},terms)})
            _,db,plan=plans[0]
            for sql,args,_ in plan.sql:
                db.execute(sql,args)
            self.rebuild_search(db,plan.counts["chat"])
            db.execute("INSERT OR REPLACE INTO kv VALUES(?,?)",(PENDING,packed(journal)))
            stored=db.execute("SELECT value_json FROM kv WHERE key=?",(FILTER,)).fetchone()
            rules=update_filter(json.loads(stored[0]) if stored else {},terms)
            db.execute("INSERT OR REPLACE INTO kv VALUES(?,?)",(FILTER,packed(rules)))
            db.commit()
            self.repair_required=True
            self.tickets[token]=(*ticket[:3],counts)
        self.finish_files()
        return self.verify(sweep,counts)

    def verify(self,sweep,counts):
        with ExitStack() as stack:
            remaining=self.describe(self.plans(stack,sweep,False))
        if remaining:
            raise ValueError("复查发现剩余记录，请重新预览。")
        for path in self.databases():
            with closing(self.connect(path,True)) as db:
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return {"verified":True,"counts":counts}
