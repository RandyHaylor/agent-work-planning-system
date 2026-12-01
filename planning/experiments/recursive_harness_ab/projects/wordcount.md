## SHORT
Level 1 "What we're doing" (word counter CLI): the user's words: "a command line tool that counts words in text files, like wc but smarter"; "I want the top 10 most common words too"; "ignore case".
Level 2 "High-level plan": a Python CLI that reads one or more files (or stdin), prints total words per file and a top-N frequency list.

## FULL
Level 1 "What we're doing" (word counter CLI): the user's words: "a command line tool that counts words in text files, like wc but smarter"; "I want the top 10 most common words too"; "ignore case"; "words are letters and apostrophes, numbers don't count"; "if I pass several files give me a total line at the end".
Level 2 "High-level plan": Python 3.11 package `wordcount`, installed with `pip install -e .`, entry point `wcount`; pytest for tests; standard library only.
Level 3 "Spikes": `argparse` covers the options (cited docs); `collections.Counter.most_common` gives a stable top-N (cited).
Level 4 "Technical plan": tokenizing, counting and formatting are pure functions; file reading and argument parsing are a thin CLI layer. Local git repo only.
Level 5 "Module specs" (approved):
- tokenizer (`wordcount/tokenize.py`): `tokenize(text: str) -> list[str]`; a word is `[A-Za-z']+`, lowercased; digits are separators.
- counter (`wordcount/count.py`): `count_words(tokens) -> WordStats` where `WordStats = {total: int, frequencies: Counter[str]}`; `merge(stats_list) -> WordStats`.
- report (`wordcount/report.py`): `format_report(name: str, stats: WordStats, top: int = 10) -> str`: a line "<name>: <total> words" then up to `top` lines "<word> <count>"; `format_total(stats) -> str`.
- cli (`wordcount/cli.py`): `main(argv: list[str]) -> int`; arguments: files (default stdin), `--top N` (default 10); exit 1 with a message on an unreadable file; prints a total line when more than one file.
