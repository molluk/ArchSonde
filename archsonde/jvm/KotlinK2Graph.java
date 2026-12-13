// SPDX-License-Identifier: GPL-3.0-only
// Адаптер-кандидат Kotlin 2.2.20: только фазы конфигурации и FIR, без IR и генерации классов.
import com.intellij.openapi.util.Disposer;
import org.jetbrains.kotlin.KtRealSourceElementKind;
import org.jetbrains.kotlin.cli.common.arguments.K2JVMCompilerArguments;
import org.jetbrains.kotlin.cli.common.messages.MessageCollector;
import org.jetbrains.kotlin.cli.common.messages.GroupingMessageCollector;
import org.jetbrains.kotlin.cli.jvm.K2JVMCompiler;
import org.jetbrains.kotlin.cli.pipeline.ArgumentsPipelineArtifact;
import org.jetbrains.kotlin.cli.pipeline.jvm.JvmConfigurationPipelinePhase;
import org.jetbrains.kotlin.cli.pipeline.jvm.JvmFrontendPipelinePhase;
import org.jetbrains.kotlin.util.CompilerType;
import org.jetbrains.kotlin.config.*;
import org.jetbrains.kotlin.diagnostics.*;
import org.jetbrains.kotlin.fir.FirElement;
import org.jetbrains.kotlin.fir.declarations.*;
import org.jetbrains.kotlin.fir.expressions.*;
import org.jetbrains.kotlin.fir.references.FirResolvedNamedReference;
import org.jetbrains.kotlin.fir.symbols.FirBasedSymbol;
import org.jetbrains.kotlin.fir.symbols.impl.FirCallableSymbol;
import org.jetbrains.kotlin.fir.symbols.impl.FirTypeParameterSymbol;
import org.jetbrains.kotlin.fir.symbols.impl.FirRegularClassSymbol;
import org.jetbrains.kotlin.fir.types.ConeClassLikeType;
import org.jetbrains.kotlin.fir.types.ConeTypeParameterType;
import org.jetbrains.kotlin.fir.resolve.providers.FirSymbolProviderKt;
import org.jetbrains.kotlin.descriptors.ClassKind;
import org.jetbrains.kotlin.fir.types.ConeErrorType;
import org.jetbrains.kotlin.fir.types.ConeKotlinType;
import org.jetbrains.kotlin.fir.types.FirResolvedTypeRef;
import org.jetbrains.kotlin.fir.types.FirTypeRef;
import org.jetbrains.kotlin.fir.visitors.FirVisitor;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

class KotlinK2Graph {
    static int count;
    static long bytes;
    static void emit(String... fields) {
        var record = new StringJoiner("\t");
        for (String f : fields) record.add(Base64.getEncoder().encodeToString(f.getBytes(StandardCharsets.UTF_8)));
        String line = record.toString();
        bytes += line.length()+1L;
        if (++count > 100000 || bytes > 16*1024*1024) throw new IllegalStateException("FIR output budget exceeded");
        System.out.println(line);
    }
    static boolean real(FirElement e) {
        return e.getSource() != null && e.getSource().getKind() == KtRealSourceElementKind.INSTANCE;
    }
    static String line(FirFile f, int offset) {
        return Integer.toString(f.getSourceFileLinesMapping().getLineByOffset(offset)+1);
    }
    // Compiler rendering is display metadata, not a canonical type or JVM descriptor.
    static String typeText(FirCallableSymbol<?> symbol) {
        return typeText(symbol.getResolvedReturnType());
    }
    static String typeText(FirTypeRef ref) {
        return ref instanceof FirResolvedTypeRef resolved ? typeText(resolved.getConeType()) : null;
    }
    static String typeText(ConeKotlinType type) {
        if (type == null || type instanceof ConeErrorType) return null;
        String text = type.toString();
        return text.isEmpty() || text.length() > 4096 || text.codePoints().anyMatch(c -> c < 32 || c == 127) ? null : text;
    }
    // Resolve type-variable chains by symbol, not by the rendered parameter name.
    static String selectedBound(FirTypeParameterSymbol parameter, Set<FirTypeParameterSymbol> seen) {
        if (seen.size() >= 32 || !seen.add(parameter) || parameter.isReified()) return null;
        var bounds = parameter.getResolvedBounds();
        if (bounds.isEmpty() || bounds.size() > 32) return null;
        ConeKotlinType first = null, concrete = null;
        for (var ref : bounds) {
            var type = ref.getConeType();
            if (type instanceof ConeTypeParameterType variable && bounds.size() == 1)
                return selectedBound(variable.getLookupTag().getTypeParameterSymbol(), seen);
            if (!(type instanceof ConeClassLikeType cls) || type instanceof ConeErrorType) return null;
            var provider = FirSymbolProviderKt.getSymbolProvider(parameter.getModuleData().getSession());
            var symbol = provider.getClassLikeSymbolByClassId(cls.getLookupTag().getClassId());
            if (!(symbol instanceof FirRegularClassSymbol regular)) return null;
            var kind = regular.getClassKind();
            if (first == null) first = type;
            if (kind != ClassKind.INTERFACE && kind != ClassKind.ANNOTATION_CLASS) {
                if (concrete != null) return null;
                concrete = type;
            }
        }
        return typeText(concrete == null ? first : concrete);
    }
    // Restrict name projection to unannotated public top-level functions.
    static boolean manglingScope(FirSimpleFunction m) {
        var status = m.getStatus();
        return m.getSymbol().getCallableId().getClassId() == null
                && status.getVisibility() == org.jetbrains.kotlin.descriptors.Visibilities.Public.INSTANCE
                && m.getAnnotations().isEmpty() && m.getTypeParameters().isEmpty()
                && m.getContextParameters().isEmpty() && !status.isExpect() && !status.isActual()
                && !status.isExternal() && !status.isOverride()
                && m.getValueParameters().size() + (m.getReceiverParameter() == null ? 0 : 1) < 255;
    }
    static String annotationId(FirAnnotation a) {
        if (a.getAnnotationTypeRef() instanceof FirResolvedTypeRef ref && ref.getConeType() instanceof ConeClassLikeType cls)
            return cls.getLookupTag().getClassId().asString();
        return "";
    }
    static String explicitName(List<FirAnnotation> annotations) {
        if (annotations.size() != 1) return null;
        var a = annotations.get(0);
        if (!annotationId(a).equals("kotlin/jvm/JvmName")) return null;
        var arg = a.getArgumentMapping().getMapping().get(org.jetbrains.kotlin.name.Name.identifier("name"));
        if (arg instanceof FirLiteralExpression literal && literal.getValue() instanceof String name
                && name.matches("[A-Za-z_][A-Za-z0-9_]*")) return name;
        return null;
    }
    static String owner(FirFile f, FirSimpleFunction m) {
        var status = m.getStatus();
        if (status.isExpect() || status.isActual() || status.isExternal()) return null;
        var id = m.getSymbol().getCallableId().getClassId();
        if (id != null) {
            if (id.isLocal() || !m.getAnnotations().isEmpty()) return null;
            String internal = id.asString().replace('.', '
        if (!clean || m.getTypeParameters().size() + m.getValueParameters().size() + m.getContextParameters().size() + (m.getReceiverParameter() == null ? 0 : 1) > 255) { emit(base); return; }
        String result = typeText(m.getSymbol());
        if (result == null) { emit(base); return; }
        var fields = new ArrayList<>(Arrays.asList(base));
        fields.add(result);
        fields.add(m.getStatus().isSuspend() ? "suspend" : "regular");
        fields.add("function_kind");
        if (manglingScope(m)) {
            fields.add("public_top_level_unannotated");
            fields.add("mangling_scope");
        }
        if (m.getTypeParameters().size() + m.getValueParameters().size() + m.getContextParameters().size()
                + (m.getReceiverParameter() == null ? 0 : 1) <= 252) {
            String candidate = owner(f,m);
            if (candidate != null && candidate.length() <= 4096) {
                fields.add(candidate);
                fields.add("owner_hint");
            }
            String explicit = explicitName(m.getAnnotations());
            if (explicit != null && explicit.length() <= 4096 && m.getSymbol().getCallableId().getClassId() == null
                    && !m.getStatus().isExpect() && !m.getStatus().isActual() && !m.getStatus().isExternal()) {
                fields.add(explicit);
                fields.add("explicit_jvm_name");
            }
        }
        for (var parameter : m.getTypeParameters()) {
            String name = parameter.getName().asString();
            if (name.length() > 255 || !name.matches("[A-Za-z_][A-Za-z0-9_]*")) { emit(base); return; }
            String bound = selectedBound(parameter.getSymbol(), Collections.newSetFromMap(new IdentityHashMap<>()));
            fields.add(bound == null ? "" : bound);
            fields.add("type_parameter:" + name);
        }
        if (m.getReceiverParameter() != null) {
            String type = typeText(m.getReceiverParameter().getTypeRef());
            if (type == null) { emit(base); return; }
            fields.add(type);
            fields.add("extension_receiver");
        }
        for (var receiver : m.getContextParameters()) {
            String type = typeText(receiver.getSymbol());
            if (type == null) { emit(base); return; }
            fields.add(type);
            fields.add("context_parameter");
        }
        for (var p : m.getValueParameters()) {
            String type = typeText(p.getSymbol());
            if (type == null) { emit(base); return; }
            fields.add(type);
            fields.add(p.isVararg() ? "vararg" : "value");
        }
        emit(fields.toArray(String[]::new));
    }
    static String underlyingType(FirRegularClass c) {
        for (var d : c.getDeclarations()) if (d instanceof FirConstructor ctor && ctor.isPrimary()) {
            if (ctor.getValueParameters().size() != 1) return null;
            return typeText(ctor.getValueParameters().get(0).getSymbol().getResolvedReturnType());
        }
        return null;
    }
    static void emitClass(FirRegularClass c, String shape, String... base) {
        if (shape.equals("value_class")) {
            String type = underlyingType(c);
            var fields = new ArrayList<>(Arrays.asList(base));
            if (type == null) fields.set(9, "unsupported");
            else {
                fields.add(type);
                fields.add("value_underlying");
            }
            emit(fields.toArray(String[]::new)); return;
        }
        if (!shape.equals("generic_reference")) { emit(base); return; }
        var fields = new ArrayList<>(Arrays.asList(base));
        Set<String> seen = new HashSet<>();
        for (var parameter : c.getTypeParameters()) {
            if (!(parameter instanceof FirTypeParameter)) { emit(base); return; }
            var symbol = parameter.getSymbol();
            String name = symbol.getName().asString();
            if (name.length() > 255 || !name.matches("[A-Za-z_][A-Za-z0-9_]*") || !seen.add(name)) {
                emit(base); return;
            }
            String bound = selectedBound(symbol, Collections.newSetFromMap(new IdentityHashMap<>()));
            fields.add(bound == null ? "" : bound);
            fields.add("type_parameter:" + name);
        }
        emit(fields.toArray(String[]::new));
    }
    record Body(FirFile file, String path, String id, FirSimpleFunction function) {}
    static void declarations(FirFile f, String path, List<FirDeclaration> declarations, String parent,
                             Map<FirBasedSymbol<?>,String> ids, List<Body> bodies, boolean clean) {
        for (var d : declarations) {
            if (!real(d)) continue;
            int offset = d.getSource().getStartOffset();
            String id = "kt:"+path+":"+offset;
            if (d instanceof FirRegularClass c && !c.getName().isSpecial()) {
                var classId = c.getSymbol().getClassId();
                String qualified = classId.asSingleFqName().asString();
                if (clean) {
                    int arity = c.getTypeParameters().size();
                    boolean reference = !classId.isLocal() && !c.getStatus().isInline() && !c.getStatus().isValue()
                            && !c.getStatus().isExpect();
                    String shape = !reference || arity > 255 || (arity > 0 && c.getStatus().isInner())
                            ? "unsupported" : arity == 0 ? "reference" : "generic_reference";
                    if (!classId.isLocal() && !c.getStatus().isExpect() && arity == 0
                            && (c.getStatus().isInline() || c.getStatus().isValue()))
                        shape = "value_class";
                    if (arity <= 255)
                        emitClass(c,shape,"class",id,c.getName().asString(),path,line(f,offset),parent,"",qualified,
                                classId.asString(),shape,Integer.toString(arity));
                    else emit("class",id,c.getName().asString(),path,line(f,offset),parent,"",qualified,
                            classId.asString(),"unsupported");
                } else emit("class",id,c.getName().asString(),path,line(f,offset),parent,"",qualified);
                declarations(f,path,c.getDeclarations(),id,ids,bodies,clean);
            } else if (d instanceof FirSimpleFunction m && !m.getName().isSpecial()) {
                ids.put(m.getSymbol(),id);
                emitMethod(f,m,clean,"method",id,m.getName().asString(),path,line(f,offset),parent,"","","","",
                        m.getSymbol().getCallableId().asSingleFqName().asString());
                bodies.add(new Body(f,path,id,m));
            }
        }
    }
    public static void main(String[] args) throws Exception {
        if (args.length != 5 || !"2.2.20".equals(KotlinCompilerVersion.getVersion()))
            throw new IllegalArgumentException("Kotlin 2.2.20 required");
        Path root = Path.of(args[0]);
        Set<String> expected = new TreeSet<>(Files.readAllLines(Path.of(args[1]),StandardCharsets.UTF_8));
        var options = new K2JVMCompilerArguments();
        options.setLanguageVersion("2.2");
        options.setApiVersion("2.2");
        options.setModuleName("archsonde_snapshot");
        options.setKotlinHome(args[4]);
        options.setJdkHome(System.getProperty("java.home"));
        options.setNoStdlib(true);
        options.setNoReflect(true);
        options.setUseFirLT(true);
        options.setDisableDefaultScriptingPlugin(true);
        options.setDisableStandardScript(true);
        options.setDestination(Path.of(args[1]).getParent().resolve("unused-output").toString());
        options.setFreeArgs(expected.stream().map(p -> root.resolve(p).toString()).toList());
        options.setClasspath(String.join(File.pathSeparator,Files.readAllLines(Path.of(args[2]),StandardCharsets.UTF_8)));
        options.setJavaSourceRoots(Files.readAllLines(Path.of(args[3]),StandardCharsets.UTF_8).stream()
                .map(p -> root.resolve(p).toString()).toArray(String[]::new));
        var collector = new GroupingMessageCollector(MessageCollector.Companion.getNONE(),false,false);
        var performance = new K2JVMCompiler().getDefaultPerformanceManager();
        performance.setCompilerType(CompilerType.K2);
        var disposable = Disposer.newDisposable();
        try {
            // Публичные входы фаз конкретного релиза; не вызываем общую CLI-компиляцию.
            var input = new ArgumentsPipelineArtifact<>(options,Services.EMPTY,disposable,collector,performance);
            var config = JvmConfigurationPipelinePhase.INSTANCE.executePhase(input);
            if (config == null || collector.hasErrors()) throw new IllegalStateException("K2 configuration failed");
            var frontend = JvmFrontendPipelinePhase.INSTANCE.executePhase(config);
            if (frontend == null) throw new IllegalStateException("K2 frontend failed");
            var result = frontend.getResult();
            var reporter = frontend.getDiagnosticCollector();
            Map<String,FirFile> files = new TreeMap<>();
            for (var output : result.getOutputs()) for (FirFile f : output.getFir()) {
                String path = root.relativize(Path.of(f.getSourceFile().getPath())).toString().replace(File.separatorChar,'/');
                if (!expected.contains(path) || files.put(path,f)!=null) throw new IllegalStateException("Unexpected FIR file");
            }
            if (!files.keySet().equals(expected)) throw new IllegalStateException("Incomplete FIR file set");
            boolean clean = !reporter.getHasErrors() && !collector.hasErrors();
            for (var entry : reporter.getDiagnosticsByFilePath().entrySet()) {
                if (entry.getKey() == null) continue;
                String path = root.relativize(Path.of(entry.getKey())).toString().replace(File.separatorChar,'/');
                if (!files.containsKey(path)) continue;
                for (var d : entry.getValue()) if (d.getSeverity()==Severity.ERROR)
                    emit("diagnostic",path,line(files.get(path),d.getElement().getStartOffset()),d.getFactoryName());
            }
            emit("coverage",clean?"clean":"partial","2.2.20");
            Map<FirBasedSymbol<?>,String> ids = new IdentityHashMap<>();
            List<Body> bodies = new ArrayList<>();
            for (var entry : files.entrySet()) declarations(entry.getValue(),entry.getKey(),entry.getValue().getDeclarations(),"file:"+entry.getKey(),ids,bodies,clean);
            for (Body body : bodies) if (body.function().getBody()!=null) {
                Set<Integer> offsets = new HashSet<>();
                body.function().getBody().accept(new FirVisitor<Void,Void>() {
                    @Override public Void visitElement(FirElement e, Void data) {
                        // Не приписываем вызовы локальных функций и лямбд внешнему методу.
                        if (!(e instanceof FirDeclaration)) e.acceptChildren(this,null); return null;
                    }
                    @Override public Void visitFunctionCall(FirFunctionCall call, Void data) {
                        if (real(call) && call.getOrigin()==FirFunctionCallOrigin.Regular && real(call.getCalleeReference())) {
                            int offset = call.getCalleeReference().getSource().getStartOffset();
                            if (offsets.add(offset)) {
                                String target="", label="", status="unresolved";
                                if (call.getCalleeReference() instanceof FirResolvedNamedReference ref) {
                                    var symbol = ref.getResolvedSymbol();
                                    target = ids.getOrDefault(symbol,"");
                                    if (!target.isEmpty()) status=clean?"resolved":"inferred";
                                    else if (symbol instanceof FirCallableSymbol<?> callable) {
                                        label=callable.getCallableId().asSingleFqName().asString();
                                        status="unindexed_target";
                                    }
                                }
                                emit("call",body.id(),target,body.path(),line(body.file(),offset),Integer.toString(offset),status,label,"","","");
                            }
                        }
                        call.acceptChildren(this,null); return null;
                    }
                },null);
            }
        } finally { Disposer.dispose(disposable); }
    }
}
);
            return internal.matches("(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z_][A-Za-z0-9_$]*") ? "L"+internal+";" : null;
        }
        String part = explicitName(f.getAnnotations());
        if (part == null) {
            if (!f.getAnnotations().isEmpty()) return null;
            String file = f.getName();
            if (!file.matches("[A-Za-z_][A-Za-z0-9_]*\\.kt")) return null;
            part = Character.toUpperCase(file.charAt(0))+file.substring(1,file.length()-3)+"Kt";
        }
        String pkg = f.getPackageDirective().getPackageFqName().asString().replace('.', '/');
        String internal = pkg.isEmpty() ? part : pkg+"/"+part;
        return internal.matches("(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z_][A-Za-z0-9_]*") ? "L"+internal+";" : null;
    }
    static void emitMethod(FirFile f, FirSimpleFunction m, boolean clean, String... base) {
        if (!clean || m.getTypeParameters().size() + m.getValueParameters().size() + m.getContextParameters().size() + (m.getReceiverParameter() == null ? 0 : 1) > 255) { emit(base); return; }
        String result = typeText(m.getSymbol());
        if (result == null) { emit(base); return; }
        var fields = new ArrayList<>(Arrays.asList(base));
        fields.add(result);
        fields.add(m.getStatus().isSuspend() ? "suspend" : "regular");
        fields.add("function_kind");
        if (manglingScope(m)) {
            fields.add("public_top_level_unannotated");
            fields.add("mangling_scope");
        }
        for (var parameter : m.getTypeParameters()) {
            String name = parameter.getName().asString();
            if (name.length() > 255 || !name.matches("[A-Za-z_][A-Za-z0-9_]*")) { emit(base); return; }
            String bound = selectedBound(parameter.getSymbol(), Collections.newSetFromMap(new IdentityHashMap<>()));
            fields.add(bound == null ? "" : bound);
            fields.add("type_parameter:" + name);
        }
        if (m.getReceiverParameter() != null) {
            String type = typeText(m.getReceiverParameter().getTypeRef());
            if (type == null) { emit(base); return; }
            fields.add(type);
            fields.add("extension_receiver");
        }
        for (var receiver : m.getContextParameters()) {
            String type = typeText(receiver.getSymbol());
            if (type == null) { emit(base); return; }
            fields.add(type);
            fields.add("context_parameter");
        }
        for (var p : m.getValueParameters()) {
            String type = typeText(p.getSymbol());
            if (type == null) { emit(base); return; }
            fields.add(type);
            fields.add(p.isVararg() ? "vararg" : "value");
        }
        emit(fields.toArray(String[]::new));
    }
    static String underlyingType(FirRegularClass c) {
        for (var d : c.getDeclarations()) if (d instanceof FirConstructor ctor && ctor.isPrimary()) {
            if (ctor.getValueParameters().size() != 1) return null;
            return typeText(ctor.getValueParameters().get(0).getSymbol().getResolvedReturnType());
        }
        return null;
    }
    static void emitClass(FirRegularClass c, String shape, String... base) {
        if (shape.equals("value_class")) {
            String type = underlyingType(c);
            var fields = new ArrayList<>(Arrays.asList(base));
            if (type == null) fields.set(9, "unsupported");
            else {
                fields.add(type);
                fields.add("value_underlying");
            }
            emit(fields.toArray(String[]::new)); return;
        }
        if (!shape.equals("generic_reference")) { emit(base); return; }
        var fields = new ArrayList<>(Arrays.asList(base));
        Set<String> seen = new HashSet<>();
        for (var parameter : c.getTypeParameters()) {
            if (!(parameter instanceof FirTypeParameter)) { emit(base); return; }
            var symbol = parameter.getSymbol();
            String name = symbol.getName().asString();
            if (name.length() > 255 || !name.matches("[A-Za-z_][A-Za-z0-9_]*") || !seen.add(name)) {
                emit(base); return;
            }
            String bound = selectedBound(symbol, Collections.newSetFromMap(new IdentityHashMap<>()));
            fields.add(bound == null ? "" : bound);
            fields.add("type_parameter:" + name);
        }
        emit(fields.toArray(String[]::new));
    }
    record Body(FirFile file, String path, String id, FirSimpleFunction function) {}
    static void declarations(FirFile f, String path, List<FirDeclaration> declarations, String parent,
                             Map<FirBasedSymbol<?>,String> ids, List<Body> bodies, boolean clean) {
        for (var d : declarations) {
            if (!real(d)) continue;
            int offset = d.getSource().getStartOffset();
            String id = "kt:"+path+":"+offset;
            if (d instanceof FirRegularClass c && !c.getName().isSpecial()) {
                var classId = c.getSymbol().getClassId();
                String qualified = classId.asSingleFqName().asString();
                if (clean) {
                    int arity = c.getTypeParameters().size();
                    boolean reference = !classId.isLocal() && !c.getStatus().isInline() && !c.getStatus().isValue()
                            && !c.getStatus().isExpect();
                    String shape = !reference || arity > 255 || (arity > 0 && c.getStatus().isInner())
                            ? "unsupported" : arity == 0 ? "reference" : "generic_reference";
                    if (!classId.isLocal() && !c.getStatus().isExpect() && arity == 0
                            && (c.getStatus().isInline() || c.getStatus().isValue()))
                        shape = "value_class";
                    if (arity <= 255)
                        emitClass(c,shape,"class",id,c.getName().asString(),path,line(f,offset),parent,"",qualified,
                                classId.asString(),shape,Integer.toString(arity));
                    else emit("class",id,c.getName().asString(),path,line(f,offset),parent,"",qualified,
                            classId.asString(),"unsupported");
                } else emit("class",id,c.getName().asString(),path,line(f,offset),parent,"",qualified);
                declarations(f,path,c.getDeclarations(),id,ids,bodies,clean);
            } else if (d instanceof FirSimpleFunction m && !m.getName().isSpecial()) {
                ids.put(m.getSymbol(),id);
                emitMethod(m,clean,"method",id,m.getName().asString(),path,line(f,offset),parent,"","","","",
                        m.getSymbol().getCallableId().asSingleFqName().asString());
                bodies.add(new Body(f,path,id,m));
            }
        }
    }
    public static void main(String[] args) throws Exception {
        if (args.length != 5 || !"2.2.20".equals(KotlinCompilerVersion.getVersion()))
            throw new IllegalArgumentException("Kotlin 2.2.20 required");
        Path root = Path.of(args[0]);
        Set<String> expected = new TreeSet<>(Files.readAllLines(Path.of(args[1]),StandardCharsets.UTF_8));
        var options = new K2JVMCompilerArguments();
        options.setLanguageVersion("2.2");
        options.setApiVersion("2.2");
        options.setModuleName("archsonde_snapshot");
        options.setKotlinHome(args[4]);
        options.setJdkHome(System.getProperty("java.home"));
        options.setNoStdlib(true);
        options.setNoReflect(true);
        options.setUseFirLT(true);
        options.setDisableDefaultScriptingPlugin(true);
        options.setDisableStandardScript(true);
        options.setDestination(Path.of(args[1]).getParent().resolve("unused-output").toString());
        options.setFreeArgs(expected.stream().map(p -> root.resolve(p).toString()).toList());
        options.setClasspath(String.join(File.pathSeparator,Files.readAllLines(Path.of(args[2]),StandardCharsets.UTF_8)));
        options.setJavaSourceRoots(Files.readAllLines(Path.of(args[3]),StandardCharsets.UTF_8).stream()
                .map(p -> root.resolve(p).toString()).toArray(String[]::new));
        var collector = new GroupingMessageCollector(MessageCollector.Companion.getNONE(),false,false);
        var performance = new K2JVMCompiler().getDefaultPerformanceManager();
        performance.setCompilerType(CompilerType.K2);
        var disposable = Disposer.newDisposable();
        try {
            // Публичные входы фаз конкретного релиза; не вызываем общую CLI-компиляцию.
            var input = new ArgumentsPipelineArtifact<>(options,Services.EMPTY,disposable,collector,performance);
            var config = JvmConfigurationPipelinePhase.INSTANCE.executePhase(input);
            if (config == null || collector.hasErrors()) throw new IllegalStateException("K2 configuration failed");
            var frontend = JvmFrontendPipelinePhase.INSTANCE.executePhase(config);
            if (frontend == null) throw new IllegalStateException("K2 frontend failed");
            var result = frontend.getResult();
            var reporter = frontend.getDiagnosticCollector();
            Map<String,FirFile> files = new TreeMap<>();
            for (var output : result.getOutputs()) for (FirFile f : output.getFir()) {
                String path = root.relativize(Path.of(f.getSourceFile().getPath())).toString().replace(File.separatorChar,'/');
                if (!expected.contains(path) || files.put(path,f)!=null) throw new IllegalStateException("Unexpected FIR file");
            }
            if (!files.keySet().equals(expected)) throw new IllegalStateException("Incomplete FIR file set");
            boolean clean = !reporter.getHasErrors() && !collector.hasErrors();
            for (var entry : reporter.getDiagnosticsByFilePath().entrySet()) {
                if (entry.getKey() == null) continue;
                String path = root.relativize(Path.of(entry.getKey())).toString().replace(File.separatorChar,'/');
                if (!files.containsKey(path)) continue;
                for (var d : entry.getValue()) if (d.getSeverity()==Severity.ERROR)
                    emit("diagnostic",path,line(files.get(path),d.getElement().getStartOffset()),d.getFactoryName());
            }
            emit("coverage",clean?"clean":"partial","2.2.20");
            Map<FirBasedSymbol<?>,String> ids = new IdentityHashMap<>();
            List<Body> bodies = new ArrayList<>();
            for (var entry : files.entrySet()) declarations(entry.getValue(),entry.getKey(),entry.getValue().getDeclarations(),"file:"+entry.getKey(),ids,bodies,clean);
            for (Body body : bodies) if (body.function().getBody()!=null) {
                Set<Integer> offsets = new HashSet<>();
                body.function().getBody().accept(new FirVisitor<Void,Void>() {
                    @Override public Void visitElement(FirElement e, Void data) {
                        // Не приписываем вызовы локальных функций и лямбд внешнему методу.
                        if (!(e instanceof FirDeclaration)) e.acceptChildren(this,null); return null;
                    }
                    @Override public Void visitFunctionCall(FirFunctionCall call, Void data) {
                        if (real(call) && call.getOrigin()==FirFunctionCallOrigin.Regular && real(call.getCalleeReference())) {
                            int offset = call.getCalleeReference().getSource().getStartOffset();
                            if (offsets.add(offset)) {
                                String target="", label="", status="unresolved";
                                if (call.getCalleeReference() instanceof FirResolvedNamedReference ref) {
                                    var symbol = ref.getResolvedSymbol();
                                    target = ids.getOrDefault(symbol,"");
                                    if (!target.isEmpty()) status=clean?"resolved":"inferred";
                                    else if (symbol instanceof FirCallableSymbol<?> callable) {
                                        label=callable.getCallableId().asSingleFqName().asString();
                                        status="unindexed_target";
                                    }
                                }
                                emit("call",body.id(),target,body.path(),line(body.file(),offset),Integer.toString(offset),status,label,"","","");
                            }
                        }
                        call.acceptChildren(this,null); return null;
                    }
                },null);
            }
        } finally { Disposer.dispose(disposable); }
    }
}
