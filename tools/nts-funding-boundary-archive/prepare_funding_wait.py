"""Apply one exact fail-closed wait classification to a disposable copy."""
import hashlib,pathlib,sys
p=pathlib.Path(sys.argv[1]);s=p.read_text()
assert hashlib.sha256(p.read_bytes()).hexdigest()=='ffe7d497452f6a9ce068de2debc355ec7e6d48f7d195ec34e66cd0c19f6712e9'
anchor='from risk_inputs import FIELDS\n'
assert s.count(anchor)==1;s=s.replace(anchor,anchor+'from funding_boundary_wait import allowed_upper_needs\n')
old="""                        len(needs)==len(periods) and set(needs)=={'period:'+k for k in periods} and"""
new="""                        allowed_upper_needs(self.workers,bound,periods,needs) and"""
assert s.count(old)==1;s=s.replace(old,new);p.write_text(s)
