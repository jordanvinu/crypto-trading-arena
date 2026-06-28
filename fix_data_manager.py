import re

with open('data_manager.py', 'r') as f:
    content = f.read()

# Remove all async wrappers
# Pattern: async def fetch_NAME(...): \n ... \n        return await ...
# Or similar. We can just delete the async wrappers completely.
import ast

class MethodRenamer(ast.NodeTransformer):
    def visit_FunctionDef(self, node):
        if node.name.endswith('_sync'):
            node.name = node.name.replace('_sync', '')
            if node.name.startswith('_'):
                node.name = node.name[1:]
        return self.generic_visit(node)

# Actually regex is safer because we want to preserve comments and formatting.
lines = content.split('\n')
new_lines = []
skip = False
for line in lines:
    if line.strip().startswith('async def fetch_'):
        skip = True
        continue
    if skip:
        # if the line is empty or indented more than the class def (4 spaces)
        if not line.strip() or line.startswith('        ') or line.startswith('\t'):
            continue
        else:
            skip = False
            
    # if it's not skipping, check if we need to rename _fetch_x_sync
    if 'def _fetch_' in line and '_sync' in line:
        line = line.replace('def _fetch_', 'def fetch_').replace('_sync', '')
    
    new_lines.append(line)

with open('data_manager.py', 'w') as f:
    f.write('\n'.join(new_lines))
    
print("Fixed data_manager.py sync methods!")
