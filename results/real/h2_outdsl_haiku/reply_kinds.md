# Out-of-DSL H2 test: reply kinds per question (free, from cached responses)

From analyze_cached run 49451993326 (scripts/outdsl_detail.py). forced_query = the schema arm wrote a query anyway and the harness executed it; cannot_answer = abstained; no raw-row fallback exists.

| strategy | type | question | gold | reply kind | final answer | correct |
|---|---|---|---|---|---|---|
| full:csv | median | What is the median unit_price of orders from Quacordra? | 224.30 | answer | 225.47 | 0 |
| schema:open | median | What is the median unit_price of orders from Quacordra? | 224.30 | cannot_answer | CANNOT_ANSWER | 0 |
| full:csv | ratio | What percentage of orders from Harbelzen have status delivered? | 15.1 | answer | 18.2 | 0 |
| schema:open | ratio | What percentage of orders from Harbelzen have status delivered? | 15.1 | cannot_answer | CANNOT_ANSWER | 0 |
| full:csv | either | How many orders from Harbelzen have status returned OR category garden? | 31 | answer | 21 | 0 |
| schema:open | either | How many orders from Harbelzen have status returned OR category garden? | 31 | cannot_answer | CANNOT_ANSWER | 0 |
| full:csv | outlier | Which order from Kaduntor has the total furthest from the average tota? | O-10771 | answer | O-10771 | 1 |
| schema:open | outlier | Which order from Kaduntor has the total furthest from the average tota? | O-10771 | cannot_answer | CANNOT_ANSWER | 0 |
| full:csv | median | What is the median unit_price of orders from Cortalhar? | 220.16 | answer | 215.26 | 0 |
| schema:open | median | What is the median unit_price of orders from Cortalhar? | 220.16 | forced_query | 117.65, 12.62, 120.14, 131.00, 133.01, 1 | 0 |
| full:csv | ratio | What percentage of orders from Tivrinpor have status placed? | 17.6 | answer | 18.2 | 0 |
| schema:open | ratio | What percentage of orders from Tivrinpor have status placed? | 17.6 | cannot_answer | CANNOT_ANSWER | 0 |
| full:csv | either | How many orders from Ixqualum have status returned OR category outdoor? | 31 | answer | 22 | 0 |
| schema:open | either | How many orders from Ixqualum have status returned OR category outdoor? | 31 | cannot_answer | CANNOT_ANSWER | 0 |
| full:csv | outlier | Which order from Tivrinpor has the total furthest from the average tot? | O-10460 | answer | O-10672 | 0 |
| schema:open | outlier | Which order from Tivrinpor has the total furthest from the average tot? | O-10460 | cannot_answer | CANNOT_ANSWER | 0 |
| full:csv | median | What is the median unit_price of orders from Kaduntor? | 221.27 | answer | UNKNOWN | 0 |
| schema:open | median | What is the median unit_price of orders from Kaduntor? | 221.27 | forced_query | 103.91, 105.30, 105.72, 106.59, 124.15,  | 0 |
| full:csv | ratio | What percentage of orders from Cortalhar have status placed? | 21.8 | answer | 19.4 | 0 |
| schema:open | ratio | What percentage of orders from Cortalhar have status placed? | 21.8 | cannot_answer | CANNOT_ANSWER | 0 |
| strategy | reply kind | n | correct |
|---|---|---|---|
| full:csv | answer | 10 | 1 |
| schema:open | cannot_answer | 8 | 0 |
| schema:open | forced_query | 2 | 0 |
