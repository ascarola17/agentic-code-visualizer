"""Small smoke benchmark; labels are illustrative, not independent user-study evidence."""
import json,time
from agent import choose,rule
cases=[({"stack":["<module>"],"variables":{"x":2}},"variables"),({"stack":["<module>"],"variables":{"a":[1,2]}},"array"),({"stack":["f","<module>"],"variables":{"n":2}},"stack")]
rows=[]
for event,label in cases:
    start=time.perf_counter(); d=choose(event)
    rows.append(dict(expected=label,fixed="variables",rule=rule(event),selected=d["view"],source=d["source"],seconds=time.perf_counter()-start))
print(json.dumps(rows,indent=2))
