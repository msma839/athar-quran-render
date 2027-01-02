import importlib.util
def validate_all(root,rows):
 spec=importlib.util.spec_from_file_location('validate_fixtures',root/'validate-fixtures.py')
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 assert len({r['segment'] for r in rows})==len(rows)
 for row in rows:mod.load_segment(row['segment'])
