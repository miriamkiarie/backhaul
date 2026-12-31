# Why it is built this way

| Choice | Instead of | Why | What it costs |
|---|---|---|---|
| Measure a real fleet first, simulate second | Only a simulation | A simulation can only return the rules I put in. The real data changed the conclusion: this fleet cannot carry return cargo at all | The real data is from another city and from 2015 |
| Straight-line distance times 1.35 | A road-routing service | No account, no cost, and anyone can check the sum. Both sides of the comparison use the same factor, so it matters less for the percentage than for the km | Km are estimates, not road distances |
| Set aside 212 far-away jobs and report the count | Deleting them quietly, or keeping them | One bad GPS point 200 km away can distort a whole day. The reader can see how many were left out | Some may be real out-of-town trips |
| Hungarian algorithm for matching trucks to loads | Only "nearest truck first" | Nearest-first makes a good first pair and can leave a terrible last one. Hungarian looks at all pairs together. The simple rules stay in, so the gain can be measured | Slower on very large fleets, harder to explain |
| Serve the most loads first, then cut empty km | Only cut empty km | Refusing every hard load would look efficient and earn nothing | Empty km can be a little higher than with nearest-first |
| DuckDB, one file | PostgreSQL | One analyst, small data, no server to look after | One writer at a time |
| Load inside one transaction, with a ledger of files | Copying files in by hand | A repeat is spotted and a bad file is set aside with the reason | More code than a one-line import |

## What I would do next

Check the Lubigi plant position on a map, replace straight lines with road distances, and ask the operators why a third
of loads go to the farther plant before recommending anything.
