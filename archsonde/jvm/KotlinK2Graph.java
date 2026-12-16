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
import org.jetbrains.kotlin.fir.types.ConeKotlinTypeProjection;
import org.jetbrains.kotlin.fir.types.ConeKotlinTypeProjectionIn;
import org.jetbrains.kotlin.fir.types.ConeTypeParameterType;
import org.jetbrains.kotlin.fir.resolve.providers.FirSymbolProviderKt;
import org.jetbrains.kotlin.descriptors.ClassKind;
import org.jetbrains.kotlin.descriptors.Modality;
import org.jetbrains.kotlin.fir.symbols.impl.FirFunctionSymbol;
import org.jetbrains.kotlin.fir.symbols.impl.FirClassSymbol;
import org.jetbrains.kotlin.fir.symbols.impl.FirConstructorSymbol;
import org.jetbrains.kotlin.fir.symbols.impl.FirVariableSymbol;
import org.jetbrains.kotlin.fir.symbols.impl.FirValueParameterSymbol;
import org.jetbrains.kotlin.fir.types.ConeFlexibleType;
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
    static boolean publishedApi(FirSimpleFunction m) {
        return m.getStatus().getVisibility() == org.jetbrains.kotlin.descriptors.Visibilities.Internal.INSTANCE
                && m.getAnnotations().size() == 1 && annotationId(m.getAnnotations().get(0)).equals("kotlin/PublishedApi");
    }
    // Modern JVM ABI; explicit annotations and overrides need separate handling.
    static String manglingScope(FirSimpleFunction m) {
        var status = m.getStatus();
        boolean member = m.getSymbol().getCallableId().getClassId() != null;
        String visibility = status.getVisibility() == org.jetbrains.kotlin.descriptors.Visibilities.Public.INSTANCE ? "public"
                : status.getVisibility() == org.jetbrains.kotlin.descriptors.Visibilities.Internal.INSTANCE ? "internal" : null;
        if (visibility == null || (!m.getAnnotations().isEmpty() && !publishedApi(m)) || !m.getTypeParameters().isEmpty()
                || !m.getContextParameters().isEmpty() || status.isExpect() || status.isActual()
                || status.isExternal() || status.isOverride()
                || m.getValueParameters().size() + (m.getReceiverParameter() == null ? 0 : 1) >= 255) return null;
        if (publishedApi(m)) return member ? "published_internal_member" : "published_internal_top_level";
        return visibility + (member ? "_member_unannotated" : "_top_level_unannotated");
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
            if (id.isLocal() || (!m.getAnnotations().isEmpty() && !publishedApi(m))) return null;
            String internal = id.asString().replace('.', '$');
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
        String scope = manglingScope(m);
        if (scope != null) {
            fields.add(scope);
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
    // Сравниваем ClassId, не отладочный рендеринг типов и не короткие имена.
    static String connectionType(ConeKotlinType type) {
        if (type instanceof ConeFlexibleType flex) {
            String lower = connectionType(flex.getLowerBound()), upper = connectionType(flex.getUpperBound());
            return lower.equals(upper) ? lower : "";
        }
        if (!(type instanceof ConeClassLikeType cls) || type instanceof ConeErrorType
                || cls.getTypeArguments().length != 0) return "";
        return cls.getLookupTag().getClassId().asString();
    }
    static boolean connectionParameters(FirFunctionSymbol<?> symbol, String result, String... params) {
        var list = symbol.getValueParameterSymbols();
        if (list.size() != params.length || !connectionType(symbol.getResolvedReturnType()).equals(result)) return false;
        for (int i = 0; i < params.length; i++)
            if (!connectionType(list.get(i).getResolvedReturnType()).equals(params[i])) return false;
        return true;
    }
    // Only source properties with an immutable, nondelegated direct object initializer.
    static FirAnonymousObject anonymousConnection(FirVariableSymbol<?> variable) {
        if (!(variable.getFir() instanceof FirProperty property) || !real(property)
                || !property.isVal() || property.getSymbol().isLocal() || property.getDelegate()!=null
                || property.getReceiverParameter()!=null || property.getStatus().getModality()!=Modality.FINAL
                || property.getStatus().isExpect() || property.getStatus().isExternal()
                || property.getGetter()==null || property.getGetter().getBody()!=null || real(property.getGetter())
                || !(property.getInitializer() instanceof FirAnonymousObjectExpression expr)) return null;
        var obj=expr.getAnonymousObject();
        if (!real(obj) || !obj.getSymbol().getResolvedSuperTypes().stream()
                .anyMatch(t -> connectionType(t).equals("android/content/ServiceConnection"))) return null;
        return obj;
    }
    // Only Java Android API symbols and known parameter shapes, not general FIR JVM identities.
    static String screenDescriptor(String id) {
        if (!id.matches("(?:[A-Za-z_$][A-Za-z0-9_$]*/)+[A-Za-z_$][A-Za-z0-9_$]*(?:\\.[A-Za-z_$][A-Za-z0-9_$]*)*")) return "";
        int split=id.lastIndexOf('/');
        return "L"+id.substring(0,split+1)+id.substring(split+1).replace('.','$')+";";
    }
    static void screenCall(FirFunctionCall call, Body body, int offset) {
        if (!(call.getCalleeReference() instanceof FirResolvedNamedReference ref)
                || !(ref.getResolvedSymbol() instanceof FirFunctionSymbol<?> api)
                || !(api.getFir().getOrigin() instanceof FirDeclarationOrigin.Java || api.getFir().getOrigin()==FirDeclarationOrigin.Enhancement.INSTANCE)
                || api.getFir().getReceiverParameter()!=null || !api.getFir().getTypeParameters().isEmpty()
                || api.getFir().getStatus().isStatic() || api.getCallableId().getClassId()==null) return;
        String owner=api.getCallableId().getClassId().asString(), d=screenDescriptor(owner), op=api.getName().asString();
        String sig="", kind="", rOwner="", resource="", fragment="", evidence="";
        int ri=-1, fi=-1;
        var args=call.getArgumentList().getArguments();
        if (args.size()!=api.getValueParameterSymbols().size()) return;
        if (Set.of("android/app/Activity","androidx/appcompat/app/AppCompatActivity","androidx/activity/ComponentActivity").contains(owner)
                && op.equals("setContentView") && connectionParameters(api,"kotlin/Unit","kotlin/Int")) {
            sig="(I)V";kind="layout";ri=0;
        } else if (owner.equals("android/view/LayoutInflater") && op.equals("inflate")) {
            if (connectionParameters(api,"android/view/View","kotlin/Int","android/view/ViewGroup")) sig="(ILandroid/view/ViewGroup;)Landroid/view/View;";
            else if (connectionParameters(api,"android/view/View","kotlin/Int","android/view/ViewGroup","kotlin/Boolean")) sig="(ILandroid/view/ViewGroup;Z)Landroid/view/View;";
            else return;
            kind="layout";ri=0;
        } else if (Set.of("android/app/FragmentTransaction","androidx/fragment/app/FragmentTransaction").contains(owner)) {
            String f=owner.substring(0,owner.lastIndexOf('/')+1)+"Fragment", fd=screenDescriptor(f);
            if (Set.of("add","replace").contains(op) && connectionParameters(api,owner,"kotlin/Int",f)) {
                sig="(I"+fd+")"+d;kind="id";ri=0;fi=1;
            } else if (Set.of("add","replace").contains(op) && connectionParameters(api,owner,"kotlin/Int",f,"kotlin/String")) {
                sig="(I"+fd+"Ljava/lang/String;)"+d;kind="id";ri=0;fi=1;
            } else if (op.equals("add") && connectionParameters(api,owner,f,"kotlin/String")) {
                sig="("+fd+"Ljava/lang/String;)"+d;fi=0;
            } else if (Set.of("remove","show","hide","attach","detach").contains(op) && connectionParameters(api,owner,f)) {
                sig="("+fd+")"+d;fi=0;
            } else return;
        } else return;
        if (ri>=0 && args.get(ri) instanceof FirPropertyAccessExpression access
                && access.getCalleeReference() instanceof FirResolvedNamedReference fieldRef
                && fieldRef.getResolvedSymbol() instanceof org.jetbrains.kotlin.fir.symbols.impl.FirFieldSymbol field
                && field.getFir().getStatus().isStatic() && connectionType(field.getResolvedReturnType()).equals("kotlin/Int")) {
            var id=field.getCallableId().getClassId();
            String name=field.getName().asString();
            if (id!=null && !id.isLocal() && name.matches("[A-Za-z_][A-Za-z0-9_]{0,127}")
                    && id.asString().matches("(?:[A-Za-z_$][A-Za-z0-9_$]*/)+R\\."+kind)) {
                rOwner=screenDescriptor(id.asString().substring(0,id.asString().lastIndexOf('.')));resource=name;
            }
        }
        if (fi>=0) {
            var arg=args.get(fi);
            if (arg instanceof FirFunctionCall ctor && real(ctor)
                    && ctor.getCalleeReference() instanceof FirResolvedNamedReference cr
                    && cr.getResolvedSymbol() instanceof FirConstructorSymbol cs) {
                var id=cs.getCallableId().getClassId();
                if (id!=null && !id.isLocal()) { fragment=screenDescriptor(id.asString());evidence="direct_new"; }
            } else if (arg instanceof FirPropertyAccessExpression access
                    && access.getCalleeReference() instanceof FirResolvedNamedReference vr
                    && vr.getResolvedSymbol() instanceof FirVariableSymbol<?> variable) {
                fragment=screenDescriptor(connectionType(variable.getResolvedReturnType()));evidence="static_type";
            }
            if (fragment.isEmpty()) evidence="";
        }
        int end=call.getSource().getEndOffset();
        if (offset<0 || end<=offset) return;
        emit("screen_call",body.id(),body.path(),line(body.file(),offset),Integer.toString(offset),Integer.toString(end),d,op,sig,kind,rOwner,resource,fragment,evidence);
    }
    // Direct receiver chain; no alias, Kotlin DSL or branch/assignment analysis.
    static FirFunctionSymbol<?> screenJavaApi(FirFunctionCall call) {
        if (!real(call) || call.getOrigin()!=FirFunctionCallOrigin.Regular || !real(call.getCalleeReference())
                || !(call.getCalleeReference() instanceof FirResolvedNamedReference ref)
                || !(ref.getResolvedSymbol() instanceof FirFunctionSymbol<?> api)
                || !(api.getFir().getOrigin() instanceof FirDeclarationOrigin.Java || api.getFir().getOrigin()==FirDeclarationOrigin.Enhancement.INSTANCE)
                || api.getFir().getReceiverParameter()!=null || !api.getFir().getTypeParameters().isEmpty()
                || api.getFir().getStatus().isStatic() || api.getCallableId().getClassId()==null
                || call.getArgumentList().getArguments().size()!=api.getValueParameterSymbols().size()) return null;
        return api;
    }
    static String screenManagerOrigin(FirExpression expr,String prefix,Body body,String[] out) {
        String manager=prefix+"FragmentManager";
        FirExpression receiver;
        String owner,name;
        if (expr instanceof FirFunctionCall c) {
            var api=screenJavaApi(c);
            if (api==null || !connectionParameters(api,manager)) return "unknown";
            owner=api.getCallableId().getClassId().asString();name=api.getName().asString();
            receiver=c.getDispatchReceiver();
        } else if (expr instanceof FirPropertyAccessExpression p && real(p)
                && p.getCalleeReference() instanceof FirResolvedNamedReference ref
                && ref.getResolvedSymbol() instanceof org.jetbrains.kotlin.fir.symbols.impl.FirSyntheticPropertySymbol prop
                && connectionType(prop.getResolvedReturnType()).equals(manager)) {
            var id=prop.getGetterId();
            if (id.getClassId()==null) return "unknown";
            owner=id.getClassId().asString();name=id.getCallableName().asString();receiver=p.getDispatchReceiver();
        } else return "unknown";
        boolean platform=prefix.equals("android/app/");
        if (!(owner.equals(prefix+"Fragment") && (Set.of("getChildFragmentManager","getFragmentManager").contains(name)
                   || !platform && Set.of("getParentFragmentManager","requireFragmentManager").contains(name))
                || platform && owner.equals("android/app/Activity") && name.equals("getFragmentManager")
                || !platform && owner.equals("androidx/fragment/app/FragmentActivity") && name.equals("getSupportFragmentManager"))) return "unknown";
        out[0]=screenDescriptor(owner);out[1]=name;
        var current=thisSymbol(receiver);
        return current instanceof FirRegularClassSymbol cls && !cls.getClassId().isLocal()
                && cls.getClassId().equals(body.function().getSymbol().getCallableId().getClassId())?"this":"other_or_implicit";
    }
    static void screenTransaction(FirFunctionCall terminal,Body body,int offset) {
        var commit=screenJavaApi(terminal);
        if (commit==null) return;
        String tx=commit.getCallableId().getClassId().asString(), op=commit.getName().asString();
        if (!Set.of("android/app/FragmentTransaction","androidx/fragment/app/FragmentTransaction").contains(tx)) return;
        if (!(Set.of("commit","commitAllowingStateLoss").contains(op) && connectionParameters(commit,"kotlin/Int")
                || Set.of("commitNow","commitNowAllowingStateLoss").contains(op) && connectionParameters(commit,"kotlin/Unit"))) return;
        String prefix=tx.substring(0,tx.lastIndexOf('/')+1), fd=prefix+"Fragment", fm=prefix+"FragmentManager";
        int start=terminal.getSource().getStartOffset(), end=terminal.getSource().getEndOffset(), beginEnd=-1;
        if (start<0 || end<=offset || start>=offset) return;
        var steps=new ArrayList<String>();boolean back=false;
        String[] origin={"",""};String receiver="unknown";
        FirExpression p=terminal.getDispatchReceiver();
        for (int i=0;i<33;i++) {
            if (!(p instanceof FirFunctionCall call)) return;
            var api=screenJavaApi(call);
            if (api==null) return;
            String owner=api.getCallableId().getClassId().asString(), name=api.getName().asString();
            if (owner.equals(fm) && name.equals("beginTransaction") && connectionParameters(api,tx)) {
                beginEnd=call.getSource().getEndOffset();
                receiver=screenManagerOrigin(call.getDispatchReceiver(),prefix,body,origin);
                break;
            }
            if (!owner.equals(tx)) return;
            if (name.equals("addToBackStack") && connectionParameters(api,tx,"kotlin/String") && !back) back=true;
            else if (Set.of("add","replace").contains(name) && (connectionParameters(api,tx,"kotlin/Int",fd)
                            || connectionParameters(api,tx,"kotlin/Int",fd,"kotlin/String"))
                     || name.equals("add") && connectionParameters(api,tx,fd,"kotlin/String")
                     || Set.of("remove","show","hide","attach","detach").contains(name) && connectionParameters(api,tx,fd)) {
                int a=call.getCalleeReference().getSource().getStartOffset(), b=call.getSource().getEndOffset();
                if (a<start || b<=a || b>=end) return;
                steps.add(a+":"+b);
            } else return;
            p=call.getDispatchReceiver();
        }
        if (beginEnd<=start || beginEnd>=end || steps.isEmpty() || steps.size()>32) return;
        Collections.reverse(steps);
        emit("screen_transaction",body.id(),body.path(),line(body.file(),offset),Integer.toString(start),Integer.toString(end),
             Integer.toString(beginEnd),screenDescriptor(tx),origin[0],origin[1],receiver,op,
             back?"requested":"not_in_chain",String.join(",",steps));
    }

    // Straight-line local flow: the transaction never escapes the declaration/known calls.
    static boolean screenLocalArgument(FirExpression expr,FirBasedSymbol<?> slot) {
        if (expr instanceof FirLiteralExpression && real(expr)) return true;
        if (thisSymbol(expr)!=null) return true;
        var symbol=binderReference(expr);
        if (symbol==slot) return false;
        if (symbol instanceof FirValueParameterSymbol) return true;
        if (symbol instanceof FirVariableSymbol<?> v && v.getFir() instanceof FirProperty p
                && p.getSymbol().isLocal() && p.getDelegate()==null) return true;
        if (symbol instanceof org.jetbrains.kotlin.fir.symbols.impl.FirFieldSymbol field
                && field.getFir().getStatus().isStatic()) return true;
        if (expr instanceof FirFunctionCall ctor && real(ctor)
                && ctor.getArgumentList().getArguments().isEmpty()
                && ctor.getCalleeReference() instanceof FirResolvedNamedReference ref
                && ref.getResolvedSymbol() instanceof FirConstructorSymbol cs) {
            var id=cs.getCallableId().getClassId();
            return id!=null && !id.isLocal();
        }
        return false;
    }
    static void screenLocalTransactions(FirBlock block,Body body) {
        var statements=block.getStatements();
        for (int i=0;i<statements.size();i++) {
            if (!(statements.get(i) instanceof FirProperty p) || !real(p)
                    || !p.getSymbol().isLocal() || p.getDelegate()!=null
                    || !(p.getInitializer() instanceof FirFunctionCall begin)) continue;
            var factory=screenJavaApi(begin);
            if (factory==null || !factory.getName().asString().equals("beginTransaction")) continue;
            String fm=factory.getCallableId().getClassId().asString();
            if (!Set.of("android/app/FragmentManager","androidx/fragment/app/FragmentManager").contains(fm)) continue;
            String prefix=fm.substring(0,fm.lastIndexOf('/')+1),tx=prefix+"FragmentTransaction",fd=prefix+"Fragment";
            if (!connectionParameters(factory,tx) || !connectionType(p.getSymbol().getResolvedReturnType()).equals(tx)) continue;
            int start=p.getSource().getStartOffset(),beginEnd=begin.getSource().getEndOffset(),previous=beginEnd;
            if (start<0 || beginEnd<=start) continue;
            String[] origin={"",""};
            String receiver=screenManagerOrigin(begin.getDispatchReceiver(),prefix,body,origin);
            var steps=new ArrayList<String>();boolean back=false;
            for (int j=i+1;j<statements.size() && j-i<=34;j++) {
                if (!(statements.get(j) instanceof FirFunctionCall call)
                        || binderReference(call.getDispatchReceiver())!=p.getSymbol()) break;
                var api=screenJavaApi(call);
                if (api==null || !api.getCallableId().getClassId().asString().equals(tx)) break;
                int a=call.getCalleeReference().getSource().getStartOffset(),b=call.getSource().getEndOffset();
                if (call.getSource().getStartOffset()<previous || a<previous || b<=a
                        || call.getArgumentList().getArguments().stream().anyMatch(arg -> !screenLocalArgument(arg,p.getSymbol()))) break;
                previous=b;
                String name=api.getName().asString();
                if (Set.of("commit","commitAllowingStateLoss").contains(name) && connectionParameters(api,"kotlin/Int")
                        || Set.of("commitNow","commitNowAllowingStateLoss").contains(name) && connectionParameters(api,"kotlin/Unit")) {
                    if (!steps.isEmpty())
                        emit("screen_fir_local_transaction",body.id(),body.path(),line(body.file(),a),
                             Integer.toString(start),Integer.toString(b),Integer.toString(beginEnd),screenDescriptor(tx),
                             origin[0],origin[1],receiver,name,back?"requested":"not_in_chain",String.join(",",steps));
                    break;
                }
                if (name.equals("addToBackStack") && connectionParameters(api,tx,"kotlin/String") && !back) back=true;
                else if (steps.size()<32 && (Set.of("add","replace").contains(name) && (connectionParameters(api,tx,"kotlin/Int",fd)
                                || connectionParameters(api,tx,"kotlin/Int",fd,"kotlin/String"))
                        || name.equals("add") && connectionParameters(api,tx,fd,"kotlin/String")
                        || Set.of("remove","show","hide","attach","detach").contains(name) && connectionParameters(api,tx,fd))) {
                    steps.add(a+":"+b);
                } else break;
            }
        }
    }

    static void connection(FirFunctionCall call, Body body, int offset,
                           Map<FirBasedSymbol<?>,String> ids, String label) {
        if (!(call.getCalleeReference() instanceof FirResolvedNamedReference ref)
                || !(ref.getResolvedSymbol() instanceof FirFunctionSymbol<?> api)) return;
        String op = api.getName().asString();
        var owner = api.getCallableId().getClassId();
        if (owner == null || !Set.of("android/content/Context", "android/content/ContextWrapper",
                    "android/app/Activity").contains(owner.asString())) return;
        int index;
        if (op.equals("bindService") && connectionParameters(api,"kotlin/Boolean",
                "android/content/Intent","android/content/ServiceConnection","kotlin/Int")) index=1;
        else if (op.equals("unbindService") && connectionParameters(api,"kotlin/Unit",
                "android/content/ServiceConnection")) index=0;
        else return;
        var args = call.getArgumentList().getArguments();
        if (args.size() != (index==1?3:1) || !(args.get(index) instanceof FirPropertyAccessExpression access)
                || !(access.getCalleeReference() instanceof FirResolvedNamedReference arg)
                || !(arg.getResolvedSymbol() instanceof FirVariableSymbol<?> variable)) return;
        FirClass declaration;
        var anonymous=anonymousConnection(variable);
        if (anonymous!=null) declaration=anonymous;
        else {
            var type = variable.getResolvedReturnType();
            if (!(type instanceof ConeClassLikeType cls) || connectionType(type).isEmpty()) return;
            var provider = FirSymbolProviderKt.getSymbolProvider(variable.getModuleData().getSession());
            var symbol = provider.getClassLikeSymbolByClassId(cls.getLookupTag().getClassId());
            if (!(symbol instanceof FirRegularClassSymbol regular) || regular.getClassKind()!=ClassKind.CLASS) return;
            var named = regular.getFir();
            if (regular.getClassId().isLocal() || named.getStatus().getModality()!=Modality.FINAL
                    || named.getStatus().isExpect() || named.getStatus().isInline() || named.getStatus().isValue()
                    || !named.getTypeParameters().isEmpty() || !real(named)) return;
            if (regular.getResolvedSuperTypes().stream().noneMatch(t -> connectionType(t).equals("android/content/ServiceConnection"))) return;
            declaration=named;
        }
        String target = ids.get(declaration.getSymbol());
        if (target==null) return;
        var fields = new ArrayList<String>(List.of("connection",body.id(),target,body.path(),
                line(body.file(),offset),Integer.toString(offset),op));
        if (op.equals("bindService")) for (var member : declaration.getDeclarations()) {
            if (!(member instanceof FirSimpleFunction m) || !real(m) || !m.getStatus().isOverride()
                    || m.getStatus().isSuspend() || m.getReceiverParameter()!=null
                    || !m.getTypeParameters().isEmpty() || !m.getAnnotations().isEmpty()
                    || !m.getContextParameters().isEmpty()) continue;
            String name=m.getName().asString(), id=ids.get(m.getSymbol());
            if (id==null) continue;
            boolean exact = switch (name) {
                case "onServiceConnected" -> connectionParameters(m.getSymbol(),"kotlin/Unit",
                        "android/content/ComponentName","android/os/IBinder");
                case "onServiceDisconnected", "onBindingDied", "onNullBinding" ->
                        connectionParameters(m.getSymbol(),"kotlin/Unit","android/content/ComponentName");
                default -> false;
            };
            if (exact) { fields.add(id); fields.add(name); }
        }
        // Не публикуем частичную или неоднозначную запись.
        if (fields.size()<=15 && new HashSet<>(fields.subList(7,fields.size())).size()==fields.size()-7) {
            emit(fields.toArray(String[]::new));
            connectionScope(call,access,variable,body,offset,op,ids);
        }
    }

    static FirBasedSymbol<?> thisSymbol(FirExpression expression) {
        // FirThisOwnerSymbol includes classifier symbols and receiver parameters in 2.2.20.
        // Only a regular class dispatch owner is evidence for the enclosing instance.
        // Never substitute an extension/context receiver's type for its actual owner.
        if (!(expression instanceof FirThisReceiverExpression receiver)) return null;
        var bound=receiver.getCalleeReference().getBoundSymbol();
        if (bound instanceof FirRegularClassSymbol owner) return owner;
        if (bound instanceof org.jetbrains.kotlin.fir.symbols.impl.FirReceiverParameterSymbol parameter
                && parameter.getContainingDeclarationSymbol() instanceof FirRegularClassSymbol owner) return owner;
        return null;
    }
    static void connectionScope(FirFunctionCall call,FirPropertyAccessExpression access,
                                FirVariableSymbol<?> variable,Body body,int offset,String op,
                                Map<FirBasedSymbol<?>,String> ids) {
        if (!(variable.getFir() instanceof FirProperty property) || !real(property)
                || !property.isVal() || property.getSymbol().isLocal() || property.getDelegate()!=null
                || property.getReceiverParameter()!=null || property.getStatus().getModality()!=Modality.FINAL
                || property.getStatus().isExpect() || property.getStatus().isExternal()
                || property.getGetter()==null || property.getGetter().getBody()!=null || real(property.getGetter())
                || property.getInitializer()==null) return;
        var current=thisSymbol(call.getDispatchReceiver());
        if (!(current instanceof FirRegularClassSymbol owner) || current!=thisSymbol(access.getDispatchReceiver())
                || owner.getClassId().isLocal() || !owner.getClassId().equals(body.function().getSymbol().getCallableId().getClassId())
                || variable.getCallableId()==null || !owner.getClassId().equals(variable.getCallableId().getClassId())
                || !owner.getFir().getDeclarations().contains(property) || !ids.containsKey(owner)) return;
        emit("connection_scope",body.id(),ids.get(owner),body.path(),line(body.file(),offset),
                Integer.toString(offset),op,Integer.toString(property.getSource().getStartOffset()));
    }
    // Direct Service override and bounded single-return shape, no JVM ABI assertion.
    static void binderReturn(Body body, Map<FirBasedSymbol<?>,String> ids) {
        var m=body.function();
        if (!m.getName().asString().equals("onBind") || !m.getStatus().isOverride()
                || m.getStatus().isSuspend() || m.getReceiverParameter()!=null
                || !m.getTypeParameters().isEmpty() || !m.getAnnotations().isEmpty()
                || !m.getContextParameters().isEmpty()
                || !connectionParameters(m.getSymbol(),"android/os/IBinder","android/content/Intent")) return;
        var ownerId=m.getSymbol().getCallableId().getClassId();
        if (ownerId==null || ownerId.isLocal()) return;
        var provider=FirSymbolProviderKt.getSymbolProvider(m.getModuleData().getSession());
        if (!(provider.getClassLikeSymbolByClassId(ownerId) instanceof FirRegularClassSymbol owner)
                || !ids.containsKey(owner) || owner.getClassKind()!=ClassKind.CLASS
                || !owner.getFir().getDeclarations().contains(m)
                || owner.getResolvedSuperTypes().stream().noneMatch(t -> connectionType(t).equals("android/app/Service"))) return;
        int methodOffset=m.getSource().getStartOffset();
        emit("binder_handler",body.id(),body.path(),line(body.file(),methodOffset));
        var block=m.getBody();
        if (block==null || block.getStatements().size()!=1
                || !(block.getStatements().get(0) instanceof FirReturnExpression ret)
                || ret.getTarget().getLabeledElement()!=m || !real(ret.getResult())) return;
        var expr=ret.getResult();
        int offset=expr.getSource().getStartOffset();
        if (expr.getSource().getElementType()==org.jetbrains.kotlin.KtNodeTypes.NULL) {
            emit("binder_return",body.id(),"",body.path(),line(body.file(),offset),Integer.toString(offset),"null_literal");
            return;
        }
        String evidence="direct_new";
        if (expr instanceof FirPropertyAccessExpression access) {
            if (!(access.getCalleeReference() instanceof FirResolvedNamedReference ref)
                    || !(ref.getResolvedSymbol() instanceof FirVariableSymbol<?> variable)
                    || !(variable.getFir() instanceof FirProperty property) || !real(property)
                    || !property.isVal() || property.getSymbol().isLocal() || property.getDelegate()!=null
                    || property.getReceiverParameter()!=null || property.getStatus().getModality()!=Modality.FINAL
                    || property.getStatus().isExpect() || property.getStatus().isExternal()
                    || property.getGetter()==null || property.getGetter().getBody()!=null || real(property.getGetter())
                    || !owner.getFir().getDeclarations().contains(property)
                    || thisSymbol(access.getDispatchReceiver())!=owner || property.getInitializer()==null) return;
            expr=property.getInitializer();evidence="final_field_new";
        }
        if (!(expr instanceof FirFunctionCall call) || !real(call)
                || !(call.getCalleeReference() instanceof FirResolvedNamedReference ref)
                || !(ref.getResolvedSymbol() instanceof FirConstructorSymbol constructor)) return;
        var targetId=constructor.getCallableId().getClassId();
        if (targetId==null || targetId.isLocal()) return;
        if (!(provider.getClassLikeSymbolByClassId(targetId) instanceof FirRegularClassSymbol target)
                || !ids.containsKey(target) || target.getClassKind()!=ClassKind.CLASS
                || !target.getFir().getTypeParameters().isEmpty()
                || target.getFir().getStatus().isExpect() || target.getFir().getStatus().isInline() || target.getFir().getStatus().isValue()
                || target.getResolvedSuperTypes().stream().noneMatch(t -> connectionType(t).equals("android/os/Binder"))) return;
        emit("binder_return",body.id(),ids.get(target),body.path(),line(body.file(),offset),Integer.toString(offset),evidence);
    }
    // Resolved callback symbols, including indexed anonymous connection objects.
    static Set<FirBasedSymbol<?>> binderCallbacks(Map<FirBasedSymbol<?>,String> ids) {
        Set<FirBasedSymbol<?>> result=Collections.newSetFromMap(new IdentityHashMap<>());
        for (var symbol:ids.keySet()) if (symbol instanceof FirClassSymbol<?> cls
                && cls.getResolvedSuperTypes().stream().anyMatch(t -> connectionType(t).equals("android/content/ServiceConnection"))) {
            for (var d:cls.getFir().getDeclarations()) if (d instanceof FirSimpleFunction m && ids.containsKey(m.getSymbol())
                    && m.getName().asString().equals("onServiceConnected") && real(m) && m.getStatus().isOverride()
                    && !m.getStatus().isSuspend() && m.getReceiverParameter()==null && m.getTypeParameters().isEmpty()
                    && m.getAnnotations().isEmpty() && m.getContextParameters().isEmpty()
                    && connectionParameters(m.getSymbol(),"kotlin/Unit","android/content/ComponentName","android/os/IBinder"))
                result.add(m.getSymbol());
        }
        return result;
    }
    static FirBasedSymbol<?> binderReference(FirExpression expr) {
        return expr instanceof FirPropertyAccessExpression access && real(access)
                && access.getCalleeReference() instanceof FirResolvedNamedReference ref ? ref.getResolvedSymbol() : null;
    }
    static FirBasedSymbol<?> binderCastArgument(FirExpression expr) {
        // FIR may wrap a repeated explicit cast argument in a smart-cast expression.
        if (expr instanceof FirSmartCastExpression smart) expr=smart.getOriginalExpression();
        return binderReference(expr);
    }
    static boolean binderApi(FirFunctionSymbol<?> api) {
        return switch (api.getName().asString()) {
            case "getInterfaceDescriptor" -> connectionParameters(api,"kotlin/String");
            case "pingBinder", "isBinderAlive" -> connectionParameters(api,"kotlin/Boolean");
            case "queryLocalInterface" -> connectionParameters(api,"android/os/IInterface","kotlin/String");
            case "transact" -> connectionParameters(api,"kotlin/Boolean","kotlin/Int","android/os/Parcel","android/os/Parcel","kotlin/Int");
            case "linkToDeath" -> connectionParameters(api,"kotlin/Unit","android/os/IBinder.DeathRecipient","kotlin/Int");
            case "unlinkToDeath" -> connectionParameters(api,"kotlin/Boolean","android/os/IBinder.DeathRecipient","kotlin/Int");
            default -> false;
        };
    }
    // Bounded, symbol-attributed request shape; missing evidence differs from explicit empty.
    static final class ParcelShape {
        final List<String> ops=new ArrayList<>();
        String token="";
        String sequence(){return ops.isEmpty()?"-":String.join(",",ops);}
        boolean add(String op,String value){
            if(ops.size()>=32 || (op.equals("token") && (!ops.isEmpty() || value.isEmpty())))return false;
            ops.add(op);if(op.equals("token"))token=value;return true;
        }
    }
    static FirFunctionSymbol<?> parcelApi(FirExpression expr) {
        if (!(expr instanceof FirFunctionCall call) || !real(call) || call.getOrigin()!=FirFunctionCallOrigin.Regular
                || !(call.getCalleeReference() instanceof FirResolvedNamedReference ref)
                || !(ref.getResolvedSymbol() instanceof FirFunctionSymbol<?> target)
                || target.getCallableId().getClassId()==null
                || !target.getCallableId().getClassId().asString().equals("android/os/Parcel")
                || target.getFir().getReceiverParameter()!=null || !target.getFir().getTypeParameters().isEmpty())return null;
        return target;
    }
    static String parcelToken(FirExpression expr) {
        if (binderReference(expr) instanceof FirVariableSymbol<?> v) {
            if (!(v.getFir() instanceof FirProperty p) || !real(p) || !p.getStatus().isConst()
                    || p.getSymbol().getCallableId()==null || p.getSymbol().getCallableId().getClassId()!=null || p.getInitializer()==null)return "";
            expr=p.getInitializer();
        }
        return expr instanceof FirLiteralExpression literal && real(literal) && literal.getValue() instanceof String s
                && s.matches("[A-Za-z0-9_.$]{1,255}")?s:"";
    }
    static boolean parcelValue(FirExpression expr) {
        if(expr instanceof FirLiteralExpression literal && real(literal))return true;
        var symbol=binderReference(expr);
        if(symbol instanceof FirValueParameterSymbol)return true;
        return symbol instanceof FirVariableSymbol<?> v && v.getFir() instanceof FirProperty p
                && p.getSymbol().isLocal() && p.isVal() && p.getDelegate()==null && real(p);
    }
    // Java String[] maps to flexible Array<String!> .. Array<out String!>? in FIR.
    // Keep this check Parcel-specific; generic connection matching remains unchanged.
    static boolean parcelStringArray(ConeKotlinType type) {
        if (type instanceof ConeFlexibleType flex)
            return parcelStringArray(flex.getLowerBound()) && parcelStringArray(flex.getUpperBound());
        if (!(type instanceof ConeClassLikeType cls) || type instanceof ConeErrorType
                || !cls.getLookupTag().getClassId().asString().equals("kotlin/Array")
                || cls.getTypeArguments().length!=1
                || !(cls.getTypeArguments()[0] instanceof ConeKotlinTypeProjection arg)
                || arg instanceof ConeKotlinTypeProjectionIn) return false;
        return connectionType(arg.getType()).equals("kotlin/String");
    }
    static boolean parcelStringArraySignature(FirFunctionSymbol<?> api, boolean write) {
        var params=api.getValueParameterSymbols();
        return write ? params.size()==1 && connectionType(api.getResolvedReturnType()).equals("kotlin/Unit")
                && parcelStringArray(params.get(0).getResolvedReturnType())
                : params.isEmpty() && parcelStringArray(api.getResolvedReturnType());
    }
    static boolean parcelWrite(FirStatement stmt,FirBasedSymbol<?> slot,ParcelShape shape) {
        if (!(stmt instanceof FirFunctionCall call) || binderReference(call.getDispatchReceiver())!=slot)return false;
        var api=parcelApi(call);var args=call.getArgumentList().getArguments();
        if(api==null || args.size()!=1)return false;
        return switch(api.getName().asString()) {
            case "writeInterfaceToken" -> connectionParameters(api,"kotlin/Unit","kotlin/String") && shape.add("token",parcelToken(args.get(0)));
            case "writeInt" -> connectionParameters(api,"kotlin/Unit","kotlin/Int") && parcelValue(args.get(0)) && shape.add("int","");
            case "writeString" -> connectionParameters(api,"kotlin/Unit","kotlin/String") && parcelValue(args.get(0)) && shape.add("string","");
            case "writeLong" -> connectionParameters(api,"kotlin/Unit","kotlin/Long") && parcelValue(args.get(0)) && shape.add("long","");
            case "writeFloat" -> connectionParameters(api,"kotlin/Unit","kotlin/Float") && parcelValue(args.get(0)) && shape.add("float","");
            case "writeDouble" -> connectionParameters(api,"kotlin/Unit","kotlin/Double") && parcelValue(args.get(0)) && shape.add("double","");
            case "writeBoolean" -> connectionParameters(api,"kotlin/Unit","kotlin/Boolean") && parcelValue(args.get(0)) && shape.add("boolean","");
            case "writeIntArray" -> connectionParameters(api,"kotlin/Unit","kotlin/IntArray") && parcelValue(args.get(0)) && shape.add("int_array","");
            case "writeLongArray" -> connectionParameters(api,"kotlin/Unit","kotlin/LongArray") && parcelValue(args.get(0)) && shape.add("long_array","");
            case "writeFloatArray" -> connectionParameters(api,"kotlin/Unit","kotlin/FloatArray") && parcelValue(args.get(0)) && shape.add("float_array","");
            case "writeDoubleArray" -> connectionParameters(api,"kotlin/Unit","kotlin/DoubleArray") && parcelValue(args.get(0)) && shape.add("double_array","");
            case "writeBooleanArray" -> connectionParameters(api,"kotlin/Unit","kotlin/BooleanArray") && parcelValue(args.get(0)) && shape.add("boolean_array","");
            case "writeByteArray" -> connectionParameters(api,"kotlin/Unit","kotlin/ByteArray") && parcelValue(args.get(0)) && shape.add("byte_array","");
            case "writeCharArray" -> connectionParameters(api,"kotlin/Unit","kotlin/CharArray") && parcelValue(args.get(0)) && shape.add("char_array","");
            case "writeStringArray" -> parcelStringArraySignature(api,true) && parcelValue(args.get(0)) && shape.add("string_array","");
            case "writeBundle" -> connectionParameters(api,"kotlin/Unit","android/os/Bundle") && parcelValue(args.get(0)) && shape.add("bundle","");
            default -> false;
        };
    }
    // Канонический формат Bundle совпадает с javac; ключи только из символов и констант.
    record BundleGroup(int end,String operation) {}
    static String bundleOperation(Map<String,String> fields) {
        var parts=new ArrayList<String>();
        for(var field:fields.entrySet())parts.add(field.getKey()+":"+field.getValue());
        return "bundle["+String.join(";",parts)+"]";
    }
    static FirProperty bundleLocal(FirStatement stmt) {
        if(!(stmt instanceof FirProperty p) || !p.getSymbol().isLocal() || !p.isVal()
                || p.getDelegate()!=null || !real(p)
                || !connectionType(p.getSymbol().getResolvedReturnType()).equals("android/os/Bundle"))return null;
        return p;
    }
    static String bundleKey(FirExpression expr) {
        if(binderReference(expr) instanceof FirVariableSymbol<?> v) {
            if(!(v.getFir() instanceof FirProperty p) || !real(p) || !p.getStatus().isConst()
                    || p.getSymbol().getCallableId()==null || p.getSymbol().getCallableId().getClassId()!=null || p.getInitializer()==null)return "";
            expr=p.getInitializer();
        }
        return expr instanceof FirLiteralExpression literal && real(literal) && literal.getValue() instanceof String s
                && s.matches("[A-Za-z0-9_.$-]{1,64}")?s:"";
    }
    static boolean bundleField(FirExpression expr,FirBasedSymbol<?> slot,boolean write,Map<String,String> fields) {
        if(!(expr instanceof FirFunctionCall call) || !real(call) || call.getOrigin()!=FirFunctionCallOrigin.Regular
                || binderReference(call.getDispatchReceiver())!=slot
                || !(call.getCalleeReference() instanceof FirResolvedNamedReference ref)
                || !(ref.getResolvedSymbol() instanceof FirFunctionSymbol<?> api)
                || api.getCallableId().getClassId()==null
                || !Set.of("android/os/Bundle","android/os/BaseBundle").contains(api.getCallableId().getClassId().asString())
                || api.getFir().getReceiverParameter()!=null || !api.getFir().getTypeParameters().isEmpty()
                || api.getFir().getStatus().isStatic())return false;
        var args=call.getArgumentList().getArguments();
        var params=api.getValueParameterSymbols();
        if(args.size()!=(write?2:1) || params.size()!=args.size()
                || !connectionType(params.get(0).getResolvedReturnType()).equals("kotlin/String"))return false;
        String name=api.getName().asString();
        if(!name.startsWith(write?"put":"get"))return false;
        ConeKotlinType valueType=write?params.get(1).getResolvedReturnType():api.getResolvedReturnType();
        if(write && (!connectionType(api.getResolvedReturnType()).equals("kotlin/Unit") || !parcelValue(args.get(1))))return false;
        String kind=switch(name.substring(3)){
            case "String" -> connectionType(valueType).equals("kotlin/String")?"string":"";
            case "Int" -> connectionType(valueType).equals("kotlin/Int")?"int":"";
            case "Long" -> connectionType(valueType).equals("kotlin/Long")?"long":"";
            case "Float" -> connectionType(valueType).equals("kotlin/Float")?"float":"";
            case "Double" -> connectionType(valueType).equals("kotlin/Double")?"double":"";
            case "Boolean" -> connectionType(valueType).equals("kotlin/Boolean")?"boolean":"";
            case "Byte" -> connectionType(valueType).equals("kotlin/Byte")?"byte":"";
            case "Short" -> connectionType(valueType).equals("kotlin/Short")?"short":"";
            case "Char" -> connectionType(valueType).equals("kotlin/Char")?"char":"";
            case "StringArray" -> parcelStringArray(valueType)?"string_array":"";
            case "IntArray" -> connectionType(valueType).equals("kotlin/IntArray")?"int_array":"";
            case "LongArray" -> connectionType(valueType).equals("kotlin/LongArray")?"long_array":"";
            case "FloatArray" -> connectionType(valueType).equals("kotlin/FloatArray")?"float_array":"";
            case "DoubleArray" -> connectionType(valueType).equals("kotlin/DoubleArray")?"double_array":"";
            case "BooleanArray" -> connectionType(valueType).equals("kotlin/BooleanArray")?"boolean_array":"";
            case "ByteArray" -> connectionType(valueType).equals("kotlin/ByteArray")?"byte_array":"";
            case "ShortArray" -> connectionType(valueType).equals("kotlin/ShortArray")?"short_array":"";
            case "CharArray" -> connectionType(valueType).equals("kotlin/CharArray")?"char_array":"";
            default -> "";
        };
        String key=bundleKey(args.get(0));
        if(kind.isEmpty() || key.isEmpty() || fields.size()>=8 || fields.containsKey(key))return false;
        fields.put(key,kind);return true;
    }
    // Bundle и его вложенный объект должны быть независимыми локальными val.
    static FirProperty freshBundle(FirStatement statement) {
        var local=bundleLocal(statement);
        if(local==null || !(local.getInitializer() instanceof FirFunctionCall fresh) || !real(fresh)
                || fresh.getOrigin()!=FirFunctionCallOrigin.Regular
                || !(fresh.getCalleeReference() instanceof FirResolvedNamedReference ref)
                || !(ref.getResolvedSymbol() instanceof FirConstructorSymbol ctor)
                || ctor.getCallableId().getClassId()==null
                || !ctor.getCallableId().getClassId().asString().equals("android/os/Bundle")
                || !ctor.getValueParameterSymbols().isEmpty()
                || !fresh.getArgumentList().getArguments().isEmpty())return null;
        return local;
    }
    static String nestedBundleKey(FirExpression expr,FirBasedSymbol<?> parent,FirBasedSymbol<?> child,boolean write) {
        if(!(expr instanceof FirFunctionCall call) || !real(call) || call.getOrigin()!=FirFunctionCallOrigin.Regular
                || binderReference(call.getDispatchReceiver())!=parent
                || !(call.getCalleeReference() instanceof FirResolvedNamedReference ref)
                || !(ref.getResolvedSymbol() instanceof FirFunctionSymbol<?> api)
                || api.getCallableId().getClassId()==null
                || !api.getCallableId().getClassId().asString().equals("android/os/Bundle")
                || api.getFir().getReceiverParameter()!=null || !api.getFir().getTypeParameters().isEmpty()
                || api.getFir().getStatus().isStatic())return "";
        var args=call.getArgumentList().getArguments();
        if(write) {
            if(!api.getName().asString().equals("putBundle") || args.size()!=2
                    || !connectionParameters(api,"kotlin/Unit","kotlin/String","android/os/Bundle")
                    || child==null || binderReference(args.get(1))!=child)return "";
        } else if(!api.getName().asString().equals("getBundle") || args.size()!=1
                || !connectionParameters(api,"android/os/Bundle","kotlin/String"))return "";
        return bundleKey(args.get(0));
    }
    static BundleGroup bundleWriteGroup(List<FirStatement> statements,int start,int limit,FirBasedSymbol<?> parcel) {
        var local=freshBundle(statements.get(start));if(local==null)return null;
        var fields=new TreeMap<String,String>();int keys=0;
        // Восемь ключей на весь объект, включая ключи вложенных Bundle.
        for(int i=start+1;i<limit && i<=start+17;i++){
            var child=freshBundle(statements.get(i));
            if(child!=null){
                var inner=new TreeMap<String,String>();boolean attached=false;
                for(int j=i+1;j<limit && j<=start+17;j++){
                    if(!(statements.get(j) instanceof FirFunctionCall call))return null;
                    String key=nestedBundleKey(call,local.getSymbol(),child.getSymbol(),true);
                    if(!key.isEmpty()){
                        if(fields.containsKey(key) || keys+inner.size()+1>8)return null;
                        fields.put(key,bundleOperation(inner));keys+=inner.size()+1;
                        i=j;attached=true;break;
                    }
                    if(!bundleField(call,child.getSymbol(),true,inner) || keys+inner.size()+1>8)return null;
                }
                if(!attached)return null;
                continue;
            }
            if(!(statements.get(i) instanceof FirFunctionCall call))return null;
            var api=parcelApi(call);var args=call.getArgumentList().getArguments();
            if(api!=null && binderReference(call.getDispatchReceiver())==parcel
                    && api.getName().asString().equals("writeBundle")
                    && connectionParameters(api,"kotlin/Unit","android/os/Bundle") && args.size()==1)
                return binderReference(args.get(0))==local.getSymbol()?new BundleGroup(i,bundleOperation(fields)):null;
            if(!bundleField(call,local.getSymbol(),true,fields) || ++keys>8)return null;
        }
        return null;
    }
    static BundleGroup bundleReadGroup(List<FirStatement> statements,int start,int limit) {
        var local=bundleLocal(statements.get(start));
        if(local==null)return new BundleGroup(start,"bundle");
        var fields=new TreeMap<String,String>();int end=start,keys=0;
        for(int i=start+1;i<limit && i<=start+8;i++){
            var expr=parcelReadExpression(statements.get(i));
            var child=bundleLocal(statements.get(i));
            String key=child==null?"":nestedBundleKey(expr,local.getSymbol(),child.getSymbol(),false);
            if(!key.isEmpty()){
                if(fields.containsKey(key) || keys>=8)break;
                var inner=new TreeMap<String,String>();int j=i+1;
                for(;j<limit && j<=start+8 && keys+inner.size()+1<8;j++){
                    if(!bundleField(parcelReadExpression(statements.get(j)),child.getSymbol(),false,inner))break;
                }
                fields.put(key,bundleOperation(inner));keys+=inner.size()+1;
                end=j-1;i=end;continue;
            }
            if(keys>=8 || !bundleField(expr,local.getSymbol(),false,fields))break;
            keys++;end=i;
        }
        return new BundleGroup(end,fields.isEmpty()?"bundle":bundleOperation(fields));
    }
    record ParcelExchange(ParcelShape request,String reply) {}
    static FirProperty freshParcel(FirExpression expr) {
        if(!(binderReference(expr) instanceof FirVariableSymbol<?> slot) || !(slot.getFir() instanceof FirProperty p)
                || !p.getSymbol().isLocal() || !p.isVal() || p.getDelegate()!=null || !real(p)
                || !connectionType(slot.getResolvedReturnType()).equals("android/os/Parcel")
                || !(p.getInitializer() instanceof FirFunctionCall obtain))return null;
        var factory=parcelApi(obtain);
        if(factory==null || !factory.getName().asString().equals("obtain") || !factory.getFir().getStatus().isStatic()
                || !connectionParameters(factory,"android/os/Parcel") || !obtain.getArgumentList().getArguments().isEmpty()
                || !(obtain.getExplicitReceiver() instanceof FirResolvedQualifier q) || q.getClassId()==null
                || !q.getClassId().asString().equals("android/os/Parcel"))return null;
        return p;
    }
    static boolean addReply(List<String> ops,String op) {
        if(op.isEmpty() || ops.size()>=32 || (op.equals("exception") && !ops.isEmpty()))return false;
        ops.add(op);return true;
    }
    static String replySequence(List<String> ops){return ops.isEmpty()?"-":String.join(",",ops);}
    static FirExpression parcelReadExpression(FirStatement stmt) {
        if(stmt instanceof FirProperty p && p.getSymbol().isLocal() && p.isVal() && p.getDelegate()==null && real(p))return p.getInitializer();
        if(stmt instanceof FirFunctionCall call)return call;
        return null;
    }
    static String clientReply(List<FirStatement> statements,int end,FirBasedSymbol<?> data,FirBasedSymbol<?> reply) {
        if(statements.size()-end>323)return "";
        var ops=new ArrayList<String>();boolean cleanup=false;
        Set<FirBasedSymbol<?>> recycled=Collections.newSetFromMap(new IdentityHashMap<>());
        for(int i=end+1;i<statements.size();i++) {
            var stmt=statements.get(i);var expr=parcelReadExpression(stmt);
            if(!(expr instanceof FirFunctionCall call))return "";
            var api=parcelApi(call);
            if(api==null || !call.getArgumentList().getArguments().isEmpty())return "";
            var receiver=binderReference(call.getDispatchReceiver());
            if(api.getName().asString().equals("recycle") && stmt==call && connectionParameters(api,"kotlin/Unit")) {
                if((receiver!=reply && receiver!=data) || !recycled.add(receiver))return "";
                cleanup=true;continue;
            }
            if(cleanup || receiver!=reply)return "";
            String op=switch(api.getName().asString()) {
                case "readInt" -> connectionParameters(api,"kotlin/Int")?"int":"";
                case "readString" -> connectionParameters(api,"kotlin/String")?"string":"";
                case "readLong" -> connectionParameters(api,"kotlin/Long")?"long":"";
                case "readFloat" -> connectionParameters(api,"kotlin/Float")?"float":"";
                case "readDouble" -> connectionParameters(api,"kotlin/Double")?"double":"";
                case "readBoolean" -> connectionParameters(api,"kotlin/Boolean")?"boolean":"";
                case "createIntArray" -> connectionParameters(api,"kotlin/IntArray")?"int_array":"";
                case "createLongArray" -> connectionParameters(api,"kotlin/LongArray")?"long_array":"";
                case "createFloatArray" -> connectionParameters(api,"kotlin/FloatArray")?"float_array":"";
                case "createDoubleArray" -> connectionParameters(api,"kotlin/DoubleArray")?"double_array":"";
                case "createBooleanArray" -> connectionParameters(api,"kotlin/BooleanArray")?"boolean_array":"";
                case "createByteArray" -> connectionParameters(api,"kotlin/ByteArray")?"byte_array":"";
                case "createCharArray" -> connectionParameters(api,"kotlin/CharArray")?"char_array":"";
                case "createStringArray" -> parcelStringArraySignature(api,false)?"string_array":"";
                case "readBundle" -> connectionParameters(api,"android/os/Bundle")?"bundle":"";
                case "readException" -> stmt==call && connectionParameters(api,"kotlin/Unit")?"exception":"";
                default -> "";
            };
            if(op.equals("bundle")){
                var group=bundleReadGroup(statements,i,statements.size());
                i=group.end();op=group.operation();
            }
            if(!addReply(ops,op))return "";
        }
        return replySequence(ops);
    }
    static ParcelExchange clientParcel(FirFunctionCall tx,Body body) {
        // Require adjacent fresh val buffers and a closed top-level request sequence.
        var args=tx.getArgumentList().getArguments();var statements=body.function().getBody().getStatements();
        int end=statements.indexOf(tx);
        if(end<0 || args.size()!=4 || !(args.get(3) instanceof FirLiteralExpression flags)
                || !real(flags) || !(flags.getValue() instanceof Number n) || (n.longValue()!=0 && n.longValue()!=1))return null;
        var code=args.get(0);
        if(!(code instanceof FirLiteralExpression) && !(binderReference(code) instanceof FirVariableSymbol<?> v
                && v.getFir() instanceof FirProperty p && p.getStatus().isConst() && v.getCallableId()!=null && v.getCallableId().getClassId()==null))return null;
        var data=freshParcel(args.get(1));if(data==null)return null;
        boolean noReply=args.get(2) instanceof FirLiteralExpression literal && real(literal) && literal.getValue()==null;
        var reply=noReply?null:freshParcel(args.get(2));
        if(!noReply && (reply==null || data==reply || n.longValue()!=0))return null;
        int begin=statements.indexOf(data),replyBegin=noReply?-1:statements.indexOf(reply);
        if(begin<0 || begin>=end || (!noReply && (replyBegin<0 || replyBegin>=end || Math.abs(begin-replyBegin)!=1)))return null;
        int first=noReply?begin:Math.max(begin,replyBegin);
        if(end-first>321)return null;
        var shape=new ParcelShape();
        for(int i=first+1;i<end;i++){
            var group=bundleWriteGroup(statements,i,end,data.getSymbol());
            if(group!=null){
                if(!shape.add(group.operation(),""))return null;
                i=group.end();continue;
            }
            if(!parcelWrite(statements.get(i),data.getSymbol(),shape))return null;
        }
        return new ParcelExchange(shape,noReply?"none":clientReply(statements,end,data.getSymbol(),reply.getSymbol()));
    }
    static ParcelExchange serverParcel(FirWhenBranch branch,Body body,boolean returnedWhen) {
        var statements=branch.getResult().getStatements();
        if(statements.isEmpty() || statements.size()>641)return null;
        var last=statements.get(statements.size()-1);
        if(last instanceof FirReturnExpression ret && ret.getTarget().getLabeledElement()==body.function())last=ret.getResult();
        else if(!returnedWhen)return null;
        if(!(last instanceof FirLiteralExpression literal) || !real(literal) || !(literal.getValue() instanceof Boolean success))return null;
        var data=body.function().getValueParameters().get(1).getSymbol();
        var reply=body.function().getValueParameters().get(2).getSymbol();
        var shape=new ParcelShape();var ops=new ArrayList<String>();boolean writing=false;
        for(int i=0;i<statements.size()-1;i++) {
            var group=bundleWriteGroup(statements,i,statements.size()-1,reply);
            if(group!=null){
                writing=true;
                if(!addReply(ops,group.operation()))return null;
                i=group.end();continue;
            }
            var stmt=statements.get(i);var expr=parcelReadExpression(stmt);
            if(!(expr instanceof FirFunctionCall call))return null;
            var api=parcelApi(call);if(api==null)return null;
            var args=call.getArgumentList().getArguments();var receiver=binderReference(call.getDispatchReceiver());
            if(!writing && receiver==data) {
                boolean valid=switch(api.getName().asString()) {
                    case "enforceInterface" -> stmt==call && args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/String") && shape.add("token",parcelToken(args.get(0)));
                    case "readInt" -> args.isEmpty() && connectionParameters(api,"kotlin/Int") && shape.add("int","");
                    case "readString" -> args.isEmpty() && connectionParameters(api,"kotlin/String") && shape.add("string","");
                    case "readLong" -> args.isEmpty() && connectionParameters(api,"kotlin/Long") && shape.add("long","");
                    case "readFloat" -> args.isEmpty() && connectionParameters(api,"kotlin/Float") && shape.add("float","");
                    case "readDouble" -> args.isEmpty() && connectionParameters(api,"kotlin/Double") && shape.add("double","");
                    case "readBoolean" -> args.isEmpty() && connectionParameters(api,"kotlin/Boolean") && shape.add("boolean","");
                    case "createIntArray" -> args.isEmpty() && connectionParameters(api,"kotlin/IntArray") && shape.add("int_array","");
                    case "createLongArray" -> args.isEmpty() && connectionParameters(api,"kotlin/LongArray") && shape.add("long_array","");
                    case "createFloatArray" -> args.isEmpty() && connectionParameters(api,"kotlin/FloatArray") && shape.add("float_array","");
                    case "createDoubleArray" -> args.isEmpty() && connectionParameters(api,"kotlin/DoubleArray") && shape.add("double_array","");
                    case "createBooleanArray" -> args.isEmpty() && connectionParameters(api,"kotlin/BooleanArray") && shape.add("boolean_array","");
                    case "createByteArray" -> args.isEmpty() && connectionParameters(api,"kotlin/ByteArray") && shape.add("byte_array","");
                    case "createCharArray" -> args.isEmpty() && connectionParameters(api,"kotlin/CharArray") && shape.add("char_array","");
                    case "createStringArray" -> args.isEmpty() && parcelStringArraySignature(api,false) && shape.add("string_array","");
                    case "readBundle" -> {
                        if(!args.isEmpty() || !connectionParameters(api,"android/os/Bundle"))yield false;
                        var read=bundleReadGroup(statements,i,statements.size()-1);
                        i=read.end();
                        yield shape.add(read.operation(),"");
                    }
                    default -> false;
                };
                if(!valid)return null;
            } else if(receiver==reply && stmt==call) {
                writing=true;
                String op=switch(api.getName().asString()) {
                    case "writeNoException" -> args.isEmpty() && connectionParameters(api,"kotlin/Unit")?"exception":"";
                    case "writeInt" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/Int") && parcelValue(args.get(0))?"int":"";
                    case "writeString" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/String") && parcelValue(args.get(0))?"string":"";
                    case "writeLong" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/Long") && parcelValue(args.get(0))?"long":"";
                    case "writeFloat" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/Float") && parcelValue(args.get(0))?"float":"";
                    case "writeDouble" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/Double") && parcelValue(args.get(0))?"double":"";
                    case "writeBoolean" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/Boolean") && parcelValue(args.get(0))?"boolean":"";
                    case "writeIntArray" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/IntArray") && parcelValue(args.get(0))?"int_array":"";
                    case "writeLongArray" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/LongArray") && parcelValue(args.get(0))?"long_array":"";
                    case "writeFloatArray" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/FloatArray") && parcelValue(args.get(0))?"float_array":"";
                    case "writeDoubleArray" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/DoubleArray") && parcelValue(args.get(0))?"double_array":"";
                    case "writeBooleanArray" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/BooleanArray") && parcelValue(args.get(0))?"boolean_array":"";
                    case "writeByteArray" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/ByteArray") && parcelValue(args.get(0))?"byte_array":"";
                    case "writeCharArray" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","kotlin/CharArray") && parcelValue(args.get(0))?"char_array":"";
                    case "writeStringArray" -> args.size()==1 && parcelStringArraySignature(api,true) && parcelValue(args.get(0))?"string_array":"";
                    case "writeBundle" -> args.size()==1 && connectionParameters(api,"kotlin/Unit","android/os/Bundle") && parcelValue(args.get(0))?"bundle":"";
                    default -> "";
                };
                if(!addReply(ops,op))return null;
            } else return null;
        }
        return new ParcelExchange(shape,success?replySequence(ops):"");
    }
    // Only source int literals and const val with a direct literal initializer.
    static String transactionCode(FirExpression expression) {
        if (!real(expression)) return "";
        if (binderReference(expression) instanceof FirVariableSymbol<?> v) {
            if (!(v.getFir() instanceof FirProperty p) || !real(p) || !p.isVal()
                    || !p.getStatus().isConst() || p.getInitializer()==null
                    || !connectionType(v.getResolvedReturnType()).equals("kotlin/Int")) return "";
            expression=p.getInitializer();
        }
        if (!(expression instanceof FirLiteralExpression literal) || !real(literal)
                || !(literal.getValue() instanceof Number number)
                || !connectionType(literal.getConeTypeOrNull()).equals("kotlin/Int")) return "";
        long value=number.longValue();
        return value>=1 && value<=0x00ffffff ? Long.toString(value) : "";
    }
    static void transactionLabels(FirExpression condition,FirWhenExpression when,Body body,int depth,ParcelExchange shape) {
        if(depth>64) return;
        if (condition instanceof FirBooleanOperatorExpression logic && logic.getKind().name().equals("OR")) {
            transactionLabels(logic.getLeftOperand(),when,body,depth+1,shape);
            transactionLabels(logic.getRightOperand(),when,body,depth+1,shape);
            return;
        }
        if (!(condition instanceof FirEqualityOperatorCall eq) || eq.getOperation()!=FirOperation.EQ
                || eq.getArgumentList().getArguments().size()!=2) return;
        var args=eq.getArgumentList().getArguments();
        if (!(args.get(0) instanceof FirWhenSubjectExpression subject) || !(subject.getCalleeReference() instanceof FirResolvedNamedReference ref)
                || ref.getResolvedSymbol()!=when.getSubjectVariable().getSymbol()) return;
        var label=args.get(1);
        String code=transactionCode(label);
        if (!code.isEmpty()) {
            int offset=label.getSource().getStartOffset();
            emit("binder_case",body.id(),body.path(),line(body.file(),offset),Integer.toString(offset),code,shape==null?"":shape.request().sequence(),shape==null?"":shape.request().token,shape==null?"":shape.reply());
        }
    }
    static void binderTransactionCases(Body body,Map<FirBasedSymbol<?>,String> ids) {
        var m=body.function();
        if (!m.getName().asString().equals("onTransact") || !m.getStatus().isOverride()
                || m.getStatus().isSuspend() || m.getReceiverParameter()!=null || !m.getTypeParameters().isEmpty()
                || !m.getAnnotations().isEmpty() || !m.getContextParameters().isEmpty()
                || !connectionParameters(m.getSymbol(),"kotlin/Boolean","kotlin/Int","android/os/Parcel","android/os/Parcel","kotlin/Int")) return;
        var ownerId=m.getSymbol().getCallableId().getClassId();
        if (ownerId==null || ownerId.isLocal()) return;
        var provider=FirSymbolProviderKt.getSymbolProvider(m.getModuleData().getSession());
        if (!(provider.getClassLikeSymbolByClassId(ownerId) instanceof FirRegularClassSymbol owner)
                || !ids.containsKey(owner) || owner.getClassKind()!=ClassKind.CLASS
                || !owner.getFir().getDeclarations().contains(m)
                || owner.getResolvedSuperTypes().stream().noneMatch(t -> connectionType(t).equals("android/os/Binder"))) return;
        emit("binder_transaction_handler",body.id(),body.path(),line(body.file(),m.getSource().getStartOffset()));
        var block=m.getBody();
        if (block==null || block.getStatements().isEmpty()) return;
        var first=block.getStatements().get(0);
        boolean returnedWhen=first instanceof FirReturnExpression ret && ret.getTarget().getLabeledElement()==m;
        if (returnedWhen) first=((FirReturnExpression)first).getResult();
        if (!(first instanceof FirWhenExpression when) || !real(when) || when.getSubjectVariable()==null || !when.getSubjectVariable().isVal()
                || binderReference(when.getSubjectVariable().getInitializer())!=m.getValueParameters().get(0).getSymbol()) return;
        for(var branch:when.getBranches()) if (!branch.getHasGuard()) transactionLabels(branch.getCondition(),when,body,0,serverParcel(branch,body,returnedWhen));
    }
    static void binderClient(FirFunctionCall call,Body body,int offset,Map<FirBasedSymbol<?>,String> ids) {
        if (!(call.getCalleeReference() instanceof FirResolvedNamedReference ref)
                || !(ref.getResolvedSymbol() instanceof FirFunctionSymbol<?> target)
                || target.getFir().getReceiverParameter()!=null || !target.getFir().getTypeParameters().isEmpty()) return;
        var ownerId=target.getCallableId().getClassId();
        if (ownerId==null || ownerId.isLocal()) return;
        var parameter=body.function().getValueParameters().get(1).getSymbol();
        var receiver=call.getDispatchReceiver();
        String mode,cast="",id="";
        if (binderReference(receiver)==parameter) {
            if (!ownerId.asString().equals("android/os/IBinder") || ids.containsKey(target) || !binderApi(target)) return;
            mode="parameter_api";
        } else {
            mode="direct_cast";
            if (binderReference(receiver) instanceof FirVariableSymbol<?> v) {
                if (!(v.getFir() instanceof FirProperty property) || !property.getSymbol().isLocal() || !property.isVal()
                        || property.getDelegate()!=null || property.getInitializer()==null || !real(property)
                        || !body.function().getBody().getStatements().contains(property)) return;
                receiver=property.getInitializer();mode="final_local_cast";
            }
            if (!(receiver instanceof FirTypeOperatorCall c) || !real(c) || c.getOperation()!=FirOperation.AS
                    || c.getArgumentList().getArguments().size()!=1
                    || binderCastArgument(c.getArgumentList().getArguments().get(0))!=parameter
                    || !(c.getConversionTypeRef() instanceof FirResolvedTypeRef type)
                    || !connectionType(type.getConeType()).equals(ownerId.asString())) return;
            var provider=FirSymbolProviderKt.getSymbolProvider(body.function().getModuleData().getSession());
            if (!(provider.getClassLikeSymbolByClassId(ownerId) instanceof FirRegularClassSymbol owner)
                    || owner.getClassKind()!=ClassKind.CLASS || !ids.containsKey(owner)
                    || !owner.getFir().getTypeParameters().isEmpty() || owner.getFir().getStatus().isInline() || owner.getFir().getStatus().isValue()
                    || owner.getFir().getStatus().isExpect() || !owner.getFir().getDeclarations().contains(target.getFir())
                    || owner.getResolvedSuperTypes().stream().noneMatch(t -> connectionType(t).equals("android/os/Binder"))) return;
            id=ids.get(target);if(id==null)return;
            cast=ownerId.asString();
        }
        String code=mode.equals("parameter_api") && target.getName().asString().equals("transact") ? transactionCode(call.getArgumentList().getArguments().get(0)) : "";
        var shape=code.isEmpty()?null:clientParcel(call,body);
        emit("binder_client",body.id(),id,body.path(),line(body.file(),offset),Integer.toString(offset),mode,cast,code,shape==null?"":shape.request().sequence(),shape==null?"":shape.request().token,shape==null?"":shape.reply());
    }
    record Body(FirFile file, String path, String id, FirSimpleFunction function) {}
    static void declarations(FirFile f, String path, List<FirDeclaration> declarations, String parent,
                             Map<FirBasedSymbol<?>,String> ids, List<Body> bodies, boolean clean) {
        for (var d : declarations) {
            if (!real(d)) continue;
            int offset = d.getSource().getStartOffset();
            String id = "kt:"+path+":"+offset;
            if (d instanceof FirRegularClass c && !c.getName().isSpecial()) {
                ids.put(c.getSymbol(),id);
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
            } else if (clean && d instanceof FirProperty property) {
                var obj=anonymousConnection(property.getSymbol());
                if (obj==null) continue;
                int origin=obj.getSource().getStartOffset();
                String objectId="kt-anonymous:"+path+":"+origin;
                if (ids.putIfAbsent(obj.getSymbol(),objectId)!=null) continue;
                emit("connection_class",objectId,"ServiceConnection (anonymous)",path,line(f,origin),parent,"");
                for (var member:obj.getDeclarations()) {
                    if (!(member instanceof FirSimpleFunction m) || !real(m) || m.getName().isSpecial()) continue;
                    int memberOffset=m.getSource().getStartOffset();
                    String methodId="kt:"+path+":"+memberOffset;
                    ids.put(m.getSymbol(),methodId);
                    // Source identity only; anonymous owner has no stable JVM descriptor.
                    emit("method",methodId,m.getName().asString(),path,line(f,memberOffset),objectId,"","","","");
                    bodies.add(new Body(f,path,methodId,m));
                }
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
                // Kotlin 2.2.20 distinguishes diagnostics with and without source.
                // Sourceless errors still set partial coverage; never invent a source position.
                for (var d : entry.getValue()) if (d.getSeverity()==Severity.ERROR
                        && d instanceof KtDiagnosticWithSource sourced)
                    emit("diagnostic",path,line(files.get(path),sourced.getElement().getStartOffset()),d.getFactoryName());
            }
            emit("coverage",clean?"clean":"partial","2.2.20");
            Map<FirBasedSymbol<?>,String> ids = new IdentityHashMap<>();
            List<Body> bodies = new ArrayList<>();
            for (var entry : files.entrySet()) declarations(entry.getValue(),entry.getKey(),entry.getValue().getDeclarations(),"file:"+entry.getKey(),ids,bodies,clean);
            var binderCallbackSymbols=clean?binderCallbacks(ids):Collections.<FirBasedSymbol<?>>emptySet();
            for (Body body : bodies) if (body.function().getBody()!=null) {
                boolean binderCallback=binderCallbackSymbols.contains(body.function().getSymbol());
                if (clean) { binderReturn(body,ids); binderTransactionCases(body,ids); }
                Set<Integer> offsets = new HashSet<>();
                body.function().getBody().accept(new FirVisitor<Void,Void>() {
                    @Override public Void visitElement(FirElement e, Void data) {
                        // Не приписываем вызовы локальных функций и лямбд внешнему методу.
                        if (!(e instanceof FirDeclaration)) e.acceptChildren(this,null); return null;
                    }
                    @Override public Void visitBlock(FirBlock block, Void data) {
                        if (clean) screenLocalTransactions(block,body);
                        block.acceptChildren(this,null); return null;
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
                                    else if (symbol instanceof FirCallableSymbol<?> callable && callable.getCallableId()!=null) {
                                        label=callable.getCallableId().asSingleFqName().asString();
                                        status="unindexed_target";
                                    }
                                }
                                emit("call",body.id(),target,body.path(),line(body.file(),offset),Integer.toString(offset),status,label,"","","");
                                if (clean && status.equals("unindexed_target")) connection(call,body,offset,ids,label);
                                if (binderCallback) binderClient(call,body,offset,ids);
                                if (clean) { screenCall(call,body,offset); screenTransaction(call,body,offset); }
                            }
                        }
                        call.acceptChildren(this,null); return null;
                    }
                },null);
            }
        } finally { Disposer.dispose(disposable); }
    }
}
