import sys
from pathlib import Path
s=Path(sys.argv[1]).read_text()
a=s.index('    static final String OBSERVER_NAMES');b=s.index('    void installObserver(long deadline)',a)
body=s[a:b]
Path(sys.argv[2]).write_text('import java.nio.file.*;\nclass ObserverExpressions {\n'+body+' public static void main(String[] args)throws Exception{\n  String source=Files.readString(Path.of(args[0])),token="12345678-1234-1234-1234-123456789abc";\n  Files.writeString(Path.of("install.js"),observerInstall(source,token));\n  Files.writeString(Path.of("probe.js"),observerProbe(token));\n  Files.writeString(Path.of("other-probe.js"),observerProbe("87654321-1234-1234-1234-123456789abc"));\n  Files.writeString(Path.of("broken-install.js"),observerInstall("throw new Error(\'failure\');",token));\n  Files.writeString(Path.of("incomplete-install.js"),observerInstall("window.ntsRollingBegin=()=>true;",token));\n  boolean reject=false;try{observerInstall(source,"unsafe");}catch(IllegalArgumentException e){reject=true;}if(!reject)throw new AssertionError();\n }\n}\n')
