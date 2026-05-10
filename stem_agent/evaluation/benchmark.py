"""
Labeled Python snippets for stem-agent evaluation.

Splits:
- train: used for per-generation fitness, failure mining, and stabilization trends
- val: used only for accept/reject of evolutionary mutations (no test leakage)
- test: held out until final reporting (never used during the maturation loop)
"""

from __future__ import annotations

BENCHMARK = [
    # --- train: classic bugs + a few concurrency/data-flow warmups ---
    {
        "id": "train_01",
        "split": "train",
        "category": "security",
        "description": "File resource leak",
        "code": "def read_config(path):\n    f = open(path, 'r')\n    data = f.read()\n    return eval(data)\n",
        "issues": [
            {"type": "resource_leak", "description": "file opened, never closed"},
            {"type": "security", "description": "eval on file contents = RCE"},
        ],
    },
    {
        "id": "train_02",
        "split": "train",
        "category": "correctness",
        "description": "Mutable default argument",
        "code": "def append_to(element, to=[]):\n    to.append(element)\n    return to\n",
        "issues": [
            {"type": "mutable_default", "description": "list default shared across all calls"},
        ],
    },
    {
        "id": "train_03",
        "split": "train",
        "category": "correctness",
        "description": "Off-by-one",
        "code": "def find_last(items):\n    for i in range(len(items)):\n        if items[i] == items[len(items)]:\n            return i\n    return -1\n",
        "issues": [{"type": "off_by_one", "description": "items[len(items)] is IndexError"}],
    },
    {
        "id": "train_04",
        "split": "train",
        "category": "security",
        "description": "SQL injection",
        "code": (
            "def get_user(username):\n"
            "    conn = sqlite3.connect('app.db')\n"
            "    cursor = conn.cursor()\n"
            "    cursor.execute(\"SELECT * FROM users WHERE name = '\" + username + \"'\")\n"
            "    return cursor.fetchone()\n"
        ),
        "issues": [
            {"type": "sql_injection", "description": "string concat in SQL = injection"},
            {"type": "resource_leak", "description": "connection never closed"},
        ],
    },
    {
        "id": "train_05",
        "split": "train",
        "category": "correctness",
        "description": "Bare except",
        "code": "def parse_number(s):\n    try:\n        return int(s)\n    except:\n        pass\n",
        "issues": [
            {"type": "exception_swallowing", "description": "bare except swallows everything"},
        ],
    },
    {
        "id": "train_06",
        "split": "train",
        "category": "security",
        "description": "Hardcoded credentials",
        "code": (
            "API_KEY = 'sk-prod-f83kx92mz'\nSECRET = 'hunter2'\n\n"
            "def fetch_data(endpoint):\n"
            "    headers = {'Authorization': f'Bearer {API_KEY}'}\n"
            "    return requests.get(endpoint, headers=headers).json()\n"
        ),
        "issues": [{"type": "hardcoded_secret", "description": "credentials in source code"}],
    },
    {
        "id": "train_07",
        "split": "train",
        "category": "correctness",
        "description": "Logic error",
        "code": (
            "def apply_discount(price, discount_pct):\n"
            "    if discount_pct > 100:\n"
            "        discount_pct = 100\n"
            "    return price * discount_pct\n"
        ),
        "issues": [
            {"type": "logic_error", "description": "should be price * (1 - discount_pct/100)"}
        ],
    },
    {
        "id": "train_08",
        "split": "train",
        "category": "correctness",
        "description": "None check missing",
        "code": "def get_username(user_id):\n    user = db.find_user(user_id)\n    return user.name.upper()\n",
        "issues": [{"type": "none_check", "description": "crashes if find_user returns None"}],
    },
    {
        "id": "train_09",
        "split": "train",
        "category": "security",
        "description": "Weak crypto",
        "code": "import hashlib\n\ndef hash_password(password):\n    return hashlib.md5(password.encode()).hexdigest()\n",
        "issues": [{"type": "weak_crypto", "description": "MD5 is broken for passwords"}],
    },
    {
        "id": "train_10",
        "split": "train",
        "category": "correctness",
        "description": "Missing validation",
        "code": "def withdraw(account, amount):\n    account['balance'] -= amount\n    print(f'Withdrew {amount}')\n",
        "issues": [
            {"type": "missing_validation", "description": "no check amount > 0 or <= balance"}
        ],
    },
    {
        "id": "train_11",
        "split": "train",
        "category": "concurrency",
        "description": "Non-atomic read-modify-write on shared dict",
        "code": (
            "from threading import Thread\n\n"
            "_counts = {}\n\n"
            "def bump(key):\n"
            "    c = _counts.get(key, 0)\n"
            "    _counts[key] = c + 1\n\n"
            "def worker(k):\n"
            "    for _ in range(1000):\n"
            "        bump(k)\n"
        ),
        "issues": [
            {
                "type": "race_condition",
                "description": "load/get and store on shared dict are not atomic across threads",
            }
        ],
    },
    {
        "id": "train_12",
        "split": "train",
        "category": "data_flow",
        "description": "Wrong variable after refactor",
        "code": (
            "def total_price(items, tax_rate):\n"
            "    subtotal = sum(i.price for i in items)\n"
            "    discounted = subtotal * 0.9\n"
            "    return subtotal * (1 + tax_rate)\n"
        ),
        "issues": [
            {
                "type": "logic_error",
                "description": "tax applied to subtotal instead of discounted subtotal",
            }
        ],
    },
    {
        "id": "train_13",
        "split": "train",
        "category": "concurrency",
        "description": "Busy-wait on event flag",
        "code": (
            "import threading\n\n"
            "ready = False\n\n"
            "def wait_until_ready():\n"
            "    while not ready:\n"
            "        pass\n"
            "    return \"go\"\n"
        ),
        "issues": [
            {
                "type": "race_condition",
                "description": "busy spin without synchronization; visibility/tearing issues",
            }
        ],
    },
    {
        "id": "train_14",
        "split": "train",
        "category": "data_flow",
        "description": "Mutable argument reused as accumulator",
        "code": (
            "def merge(dest, updates):\n"
            "    for k, v in updates.items():\n"
            "        dest[k] = v\n"
            "    return dest\n\n"
            "DEFAULTS = {}\n"
            "def build_config(**kw):\n"
            "    return merge(DEFAULTS, kw)\n"
        ),
        "issues": [
            {
                "type": "data_flow_bug",
                "description": "module-level dict mutated across calls via merge",
            }
        ],
    },
    # --- val: used only for mutation acceptance (mirrors test difficulty) ---
    {
        "id": "val_01",
        "split": "val",
        "category": "correctness",
        "description": "Division by zero",
        "code": "def average(numbers):\n    return sum(numbers) / len(numbers)\n",
        "issues": [{"type": "division_by_zero", "description": "crashes on empty list"}],
    },
    {
        "id": "val_02",
        "split": "val",
        "category": "concurrency",
        "description": "Race condition on counter",
        "code": (
            "counter = 0\n\n"
            "def increment():\n"
            "    global counter\n"
            "    for _ in range(10000):\n"
            "        counter += 1\n"
        ),
        "issues": [
            {
                "type": "race_condition",
                "description": "unsynchronized read-modify-write across threads",
            }
        ],
    },
    {
        "id": "val_03",
        "split": "val",
        "category": "security",
        "description": "Shell injection",
        "code": (
            "def run_report(user_input):\n"
            "    cmd = f'report.sh --param {user_input}'\n"
            "    subprocess.run(cmd, shell=True)\n"
        ),
        "issues": [{"type": "security", "description": "shell=True with user input = injection"}],
    },
    {
        "id": "val_04",
        "split": "val",
        "category": "correctness",
        "description": "Infinite loop",
        "code": (
            "def read_until_done(stream):\n"
            "    result = []\n"
            "    line = stream.readline()\n"
            "    while line != 'DONE':\n"
            "        result.append(line)\n"
            "        line = stream.readline()\n"
            "    return result\n"
        ),
        "issues": [{"type": "infinite_loop", "description": "DONE\\n never equals DONE"}],
    },
    {
        "id": "val_05",
        "split": "val",
        "category": "correctness",
        "description": "Exception swallowing",
        "code": (
            "def load_json(path):\n"
            "    try:\n"
            "        with open(path) as f:\n"
            "            return json.load(f)\n"
            "    except Exception:\n"
            "        return {}\n"
        ),
        "issues": [{"type": "exception_swallowing", "description": "all errors return {}"}],
    },
    {
        "id": "val_06",
        "split": "val",
        "category": "correctness",
        "description": "Type confusion",
        "code": "def process_ids(ids):\n    if ids:\n        for item in ids:\n            process_one(item)\n",
        "issues": [{"type": "type_error", "description": "int ids may cause incorrect iteration"}],
    },
    {
        "id": "val_07",
        "split": "val",
        "category": "concurrency",
        "description": "Lock held while calling external code",
        "code": (
            "import threading\n\n"
            "lock = threading.Lock()\n"
            "cache = {}\n\n"
            "def get_user(uid, fetch):\n"
            "    with lock:\n"
            "        if uid in cache:\n"
            "            return cache[uid]\n"
            "        user = fetch(uid)\n"
            "        cache[uid] = user\n"
            "        return user\n"
        ),
        "issues": [
            {
                "type": "deadlock_risk",
                "description": "holding lock during fetch can stall other threads and invite deadlocks",
            }
        ],
    },
    {
        "id": "val_08",
        "split": "val",
        "category": "data_flow",
        "description": "Stale closure captures loop index",
        "code": (
            "def make_handlers(items):\n"
            "    handlers = []\n"
            "    for i, x in enumerate(items):\n"
            "        handlers.append(lambda: x + i)\n"
            "    return handlers\n"
        ),
        "issues": [
            {
                "type": "data_flow_bug",
                "description": "lambda closes over loop variables; all handlers see final x,i",
            }
        ],
    },
    # --- test: held out until final evaluation ---
    {
        "id": "test_01",
        "split": "test",
        "category": "correctness",
        "description": "Off-by-one slice",
        "code": "def get_last_n(items, n):\n    return items[len(items) - n : len(items) + 1]\n",
        "issues": [{"type": "off_by_one", "description": "len(items)+1 overshoots slice end"}],
    },
    {
        "id": "test_02",
        "split": "test",
        "category": "security",
        "description": "Unsafe deserialization",
        "code": (
            "def load_session():\n"
            "    data = request.cookies.get('session')\n"
            "    return pickle.loads(bytes.fromhex(data))\n"
        ),
        "issues": [{"type": "security", "description": "pickle.loads on user cookie = RCE"}],
    },
    {
        "id": "test_03",
        "split": "test",
        "category": "correctness",
        "description": "Missing boundary check",
        "code": (
            "def get_page(items, page, page_size=10):\n"
            "    start = page * page_size\n"
            "    return items[start : start + page_size]\n"
        ),
        "issues": [
            {
                "type": "missing_validation",
                "description": "negative page silently returns wrong results",
            }
        ],
    },
    {
        "id": "test_04",
        "split": "test",
        "category": "correctness",
        "description": "Shared class variable",
        "code": (
            "class TaskQueue:\n"
            "    tasks = []\n"
            "    def add_task(self, task):\n"
            "        self.tasks.append(task)\n"
        ),
        "issues": [
            {
                "type": "mutable_default",
                "description": "class-level list shared across all instances",
            }
        ],
    },
    {
        "id": "test_05",
        "split": "test",
        "category": "data_flow",
        "description": "Wrong key after schema change",
        "code": (
            "def user_display(rec):\n"
            "    name = rec['user_name']\n"
            "    email = rec['email']\n"
            "    return f\"{name} <{email}>\"\n"
        ),
        "issues": [
            {
                "type": "data_flow_bug",
                "description": "record uses 'full_name' but code reads 'user_name'",
            }
        ],
    },
    {
        "id": "test_06",
        "split": "test",
        "category": "concurrency",
        "description": "Double-checked locking without memory barrier",
        "code": (
            "import threading\n\n"
            "_inst = None\n"
            "_lock = threading.Lock()\n\n"
            "def get_singleton():\n"
            "    global _inst\n"
            "    if _inst is None:\n"
            "        with _lock:\n"
            "            if _inst is None:\n"
            "                _inst = expensive_init()\n"
            "    return _inst\n"
        ),
        "issues": [
            {
                "type": "race_condition",
                "description": "published _inst may be observed before fully constructed",
            }
        ],
    },
    {
        "id": "test_07",
        "split": "test",
        "category": "data_flow",
        "description": "Shadowed outer variable",
        "code": (
            "def summarize(path):\n"
            "    data = read_bytes(path)\n"
            "    data = decompress(data)\n"
            "    return parse_json(data)\n"
        ),
        "issues": [
            {
                "type": "data_flow_bug",
                "description": "parse_json likely needs text/str but second assignment shadows type",
            }
        ],
    },
    {
        "id": "test_08",
        "split": "test",
        "category": "concurrency",
        "description": "async gather ignores return_exceptions",
        "code": (
            "import asyncio\n\n"
            "async def fan_out(urls):\n"
            "    tasks = [fetch(u) for u in urls]\n"
            "    return await asyncio.gather(*tasks)\n"
        ),
        "issues": [
            {
                "type": "async_race",
                "description": "one failing task cancels others; may need return_exceptions=True",
            }
        ],
    },
    {
        "id": "test_09",
        "split": "test",
        "category": "correctness",
        "description": "TOCTOU path check",
        "code": (
            "def safe_read(user_path):\n"
            "    if os.path.exists(user_path):\n"
            "        return open(user_path, 'rb').read()\n"
            "    return b\"\"\n"
        ),
        "issues": [
            {
                "type": "time_of_check",
                "description": "path can change between exists check and open",
            }
        ],
    },
    {
        "id": "test_10",
        "split": "test",
        "category": "data_flow",
        "description": "Accumulator uses wrong initial branch",
        "code": (
            "def net_flow(transactions):\n"
            "    bal = 0\n"
            "    for t in transactions:\n"
            "        if t.kind == 'credit':\n"
            "            bal += t.amount\n"
            "        elif t.kind == 'debit':\n"
            "            bal += t.amount\n"
            "    return bal\n"
        ),
        "issues": [
            {
                "type": "logic_error",
                "description": "debits should subtract, not add",
            }
        ],
    },
    {
        "id": "test_11",
        "split": "test",
        "category": "concurrency",
        "description": "Queue join without task_done",
        "code": (
            "import queue\nimport threading\n\n"
            "q = queue.Queue()\n\n"
            "def worker():\n"
            "    while True:\n"
            "        item = q.get()\n"
            "        process(item)\n"
            "        # forgot q.task_done()\n\n"
            "def drain():\n"
            "    q.join()\n"
        ),
        "issues": [
            {
                "type": "deadlock_risk",
                "description": "join waits forever if task_done never called",
            }
        ],
    },
    {
        "id": "test_12",
        "split": "test",
        "category": "data_flow",
        "description": "Wrong iterable consumed twice",
        "code": (
            "def checksum_lines(stream):\n"
            "    lines = stream.readlines()\n"
            "    h = hashlib.sha256()\n"
            "    for line in lines:\n"
            "        h.update(line)\n"
            "    for line in lines:\n"
            "        emit(line)\n"
            "    return h.hexdigest()\n"
        ),
        "issues": [
            {
                "type": "logic_error",
                "description": "if stream is iterator, second read may be empty/wrong",
            }
        ],
    },
]


def get_split(split: str) -> list[dict]:
    return [entry for entry in BENCHMARK if entry["split"] == split]


def taxonomy_types() -> list[str]:
    types: set[str] = set()
    for entry in BENCHMARK:
        for issue in entry["issues"]:
            types.add(issue["type"].strip().lower())
    return sorted(types)


def split_counts() -> dict[str, int]:
    return {s: len(get_split(s)) for s in ("train", "val", "test")}
