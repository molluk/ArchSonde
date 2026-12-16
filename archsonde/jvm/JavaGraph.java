// SPDX-License-Identifier: GPL-3.0-only
import com.sun.source.tree.*;
import com.sun.source.util.*;
import javax.lang.model.element.*;
import javax.lang.model.type.*;
import javax.lang.model.util.*;
import javax.tools.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.io.*;

/** Изолированный анализатор Java: AST и атрибуция символов без генерации байткода. */
public class JavaGraph {
    static final Base64.Encoder B64 = Base64.getEncoder();
    static int records = 0;
    static long bytes = 0;
    static void emit(String... fields) {
        var out = new StringJoiner("\t");
        for (String field : fields) {
            out.add(B64.encodeToString(field.getBytes(StandardCharsets.UTF_8)));
        }
        String line = out.toString();
        bytes += line.length() + 1L;
        if (++records > 100000 || bytes > 32L * 1024 * 1024)
            throw new IllegalStateException("Graph output budget exceeded");
        System.out.println(line);
    }

    /** Сигнатуры JVM строятся по erasure; ошибочные типы не угадываем. */
    static String descriptor(TypeMirror type, Types types, Elements elements) {
        if (type == null || type.getKind() == TypeKind.ERROR) return "";
        TypeMirror erased = types.erasure(type);
        return switch (erased.getKind()) {
            case BOOLEAN -> "Z"; case BYTE -> "B"; case SHORT -> "S";
            case INT -> "I"; case LONG -> "J"; case CHAR -> "C";
            case FLOAT -> "F"; case DOUBLE -> "D"; case VOID -> "V";
            case ARRAY -> {
                String d = descriptor(((ArrayType) erased).getComponentType(), types, elements);
                yield d.isEmpty() ? "" : "[" + d;
            }
            case DECLARED -> {
                var e = ((DeclaredType) erased).asElement();
                yield e instanceof TypeElement t && !elements.getBinaryName(t).toString().isEmpty()
                    ? "L" + elements.getBinaryName(t).toString().replace('.', '/') + ";" : "";
            }
            default -> "";
        };
    }
    static String signature(ExecutableElement method, Types types, Elements elements) {
        StringBuilder result = new StringBuilder("(");
        for (var p : method.getParameters()) {
            String d = descriptor(p.asType(), types, elements);
            if (d.isEmpty()) return "";
            result.append(d);
        }
        String d = descriptor(method.getReturnType(), types, elements);
        return d.isEmpty() ? "" : result.append(')').append(d).toString();
    }

    static final class Scanner extends TreePathScanner<Void, Void> {
        final Trees trees;
        final Types types;
        final Elements elements;
        final CompilationUnitTree unit;
        final Path root;
        final String file;
        final Map<Element, String> declarations;
        final boolean calls, clean;
        String owner = "", method = "";
        VariableElement activeBinderParameter;
        Scanner(Trees trees, Types types, Elements elements, CompilationUnitTree unit, Path root,
                Map<Element, String> declarations, boolean calls, boolean clean) {
            this.trees = trees; this.types = types; this.elements = elements; this.unit = unit;
            this.root = root; this.declarations = declarations; this.calls = calls; this.clean = clean;
            file = root.relativize(Path.of(unit.getSourceFile().toUri())).toString().replace(File.separatorChar, '/');
        }
        long start(Tree node) { return trees.getSourcePositions().getStartPosition(unit, node); }
        boolean real(Tree node) { return start(node) >= 0 && trees.getSourcePositions().getEndPosition(unit, node) >= start(node); }
        String line(Tree node) { return Long.toString(unit.getLineMap().getLineNumber(start(node))); }
        String id(Tree node, String kind) { return kind + ":" + file + ":" + start(node); }
        @Override public Void visitClass(ClassTree node, Void unused) {
            if (!real(node)) return null;
            String oldOwner = owner, oldMethod = method;
            owner = id(node, "class"); method = "";
            Element e = trees.getElement(getCurrentPath());
            if (!calls) {
                if (e != null) declarations.put(e, owner);
                String d = e instanceof TypeElement t && (t.getNestingKind() == NestingKind.TOP_LEVEL || t.getNestingKind() == NestingKind.MEMBER)
                    ? descriptor(t.asType(), types, elements) : "";
                boolean anonymous = clean && e instanceof TypeElement t && t.getNestingKind()==NestingKind.ANONYMOUS
                    && t.getInterfaces().stream().anyMatch(it -> descriptor(it,types,elements).equals("Landroid/content/ServiceConnection;"));
                emit(anonymous?"connection_class":"class", owner, anonymous?"ServiceConnection (anonymous)":node.getSimpleName().toString(), file, line(node), d, oldOwner);
            }
            try { return super.visitClass(node, unused); }
            finally { owner = oldOwner; method = oldMethod; }
        }
        @Override public Void visitMethod(MethodTree node, Void unused) {
            if (!real(node) || owner.isEmpty()) return null; // Синтетические конструкторы javac исключаем.
            String old = method;
            method = id(node, "method");
            Element e = trees.getElement(getCurrentPath());
            if (!calls) {
                if (e != null) declarations.put(e, method);
                // Конструкторы могут иметь скрытые JVM-параметры, пока не сопоставляем их с DEX.
                String sig = e instanceof ExecutableElement m && m.getKind() == ElementKind.METHOD
                    ? signature(m, types, elements) : "";
                emit("method", method, node.getName().toString(), file, line(node), sig, owner);
            }
            binderReturn(node,e);
            binderTransactionCases(node,e);
            var oldBinderParameter=activeBinderParameter;
            activeBinderParameter=binderParameter(e,node);
            try { return super.visitMethod(node, unused); }
            finally { method = old; activeBinderParameter=oldBinderParameter; }
        }
        // Only a direct single return of null or a freshly constructed named source Binder.
        void binderReturn(MethodTree node, Element element) {
            if (!calls || !clean || !(element instanceof ExecutableElement m)
                    || !(m.getEnclosingElement() instanceof TypeElement cls)
                    || !m.getSimpleName().contentEquals("onBind")
                    || !signature(m,types,elements).equals("(Landroid/content/Intent;)Landroid/os/IBinder;")) return;
            TypeElement service=elements.getTypeElement("android.app.Service");
            TypeElement binder=elements.getTypeElement("android.os.Binder");
            if (service==null || binder==null || !types.isSubtype(cls.asType(),service.asType())
                    || service.getEnclosedElements().stream().noneMatch(e -> e instanceof ExecutableElement base
                        && base.getSimpleName().contentEquals("onBind")
                        && signature(base,types,elements).equals("(Landroid/content/Intent;)Landroid/os/IBinder;")
                        && elements.overrides(m,base,cls))) return;
            if (node.getBody()==null || node.getBody().getStatements().size()!=1
                    || !(node.getBody().getStatements().get(0) instanceof ReturnTree ret)
                    || ret.getExpression()==null || !real(ret)) return;
            ExpressionTree expr=ret.getExpression();
            if (expr.getKind()==Tree.Kind.NULL_LITERAL) {
                emit("binder_return",method,"",file,line(ret),Long.toString(start(ret)),"null_literal");
                return;
            }
            var exprPath=new TreePath(new TreePath(new TreePath(getCurrentPath(),node.getBody()),ret),expr);
            String evidence="direct_new";
            if (expr instanceof IdentifierTree || (expr instanceof MemberSelectTree select
                    && select.getExpression() instanceof IdentifierTree ident && ident.getName().contentEquals("this"))) {
                if (!(trees.getElement(exprPath) instanceof VariableElement field)
                        || field.getKind()!=ElementKind.FIELD || !field.getModifiers().contains(Modifier.FINAL)
                        || field.getModifiers().contains(Modifier.STATIC) || !field.getEnclosingElement().equals(cls)) return;
                var declaration=trees.getPath(field);
                if (declaration==null || !(declaration.getLeaf() instanceof VariableTree v)
                        || v.getInitializer()==null) return;
                expr=v.getInitializer();exprPath=new TreePath(declaration,expr);evidence="final_field_new";
            }
            if (!(expr instanceof NewClassTree init) || init.getClassBody()!=null) return;
            TypeMirror type=trees.getTypeMirror(exprPath);
            if (!(type instanceof DeclaredType declared) || !(declared.asElement() instanceof TypeElement target)
                    || !Set.of(NestingKind.TOP_LEVEL,NestingKind.MEMBER).contains(target.getNestingKind())
                    || !target.getTypeParameters().isEmpty() || !types.isSubtype(type,binder.asType())) return;
            String id=declarations.get(target);
            if (id!=null) emit("binder_return",method,id,file,line(ret),Long.toString(start(ret)),evidence);
        }
        // Only a compiler-verified ServiceConnection override with an unmodified IBinder parameter.
        VariableElement binderParameter(Element element, MethodTree node) {
            if (!calls || !clean || !(element instanceof ExecutableElement m)
                    || !(m.getEnclosingElement() instanceof TypeElement cls)
                    || !m.getSimpleName().contentEquals("onServiceConnected")
                    || !signature(m,types,elements).equals("(Landroid/content/ComponentName;Landroid/os/IBinder;)V")
                    || node.getBody()==null) return null;
            TypeElement iface=elements.getTypeElement("android.content.ServiceConnection");
            if (iface==null || !types.isSubtype(cls.asType(),iface.asType())
                    || iface.getEnclosedElements().stream().noneMatch(e -> e instanceof ExecutableElement base
                        && base.getSimpleName().contentEquals("onServiceConnected")
                        && signature(base,types,elements).equals("(Landroid/content/ComponentName;Landroid/os/IBinder;)V")
                        && elements.overrides(m,base,cls))) return null;
            VariableElement parameter=m.getParameters().get(1);
            boolean[] written={false};
            new TreePathScanner<Void,Void>() {
                void check(ExpressionTree expression) {
                    var path=new TreePath(getCurrentPath(),expression);
                    if (parameter.equals(trees.getElement(unparen(path)))) written[0]=true;
                }
                @Override public Void visitAssignment(AssignmentTree n,Void d) {
                    check(n.getVariable());return super.visitAssignment(n,d);
                }
                @Override public Void visitCompoundAssignment(CompoundAssignmentTree n,Void d) {
                    check(n.getVariable());return super.visitCompoundAssignment(n,d);
                }
                @Override public Void visitUnary(UnaryTree n,Void d) {
                    switch(n.getKind()) {
                        case PREFIX_INCREMENT,PREFIX_DECREMENT,POSTFIX_INCREMENT,POSTFIX_DECREMENT -> check(n.getExpression());
                        default -> {}
                    }
                    return super.visitUnary(n,d);
                }
            }.scan(new TreePath(getCurrentPath(),node.getBody()),null);
            return written[0]?null:parameter;
        }
        static TreePath unparen(TreePath path) {
            while (path.getLeaf() instanceof ParenthesizedTree p) path=new TreePath(path,p.getExpression());
            return path;
        }
        // Closed straight-line sequences only; an empty sequence is explicit, not missing evidence.
        static final class ParcelShape {
            final List<String> operations=new ArrayList<>();
            String token="";
            String sequence(){return operations.isEmpty()?"-":String.join(",",operations);}
            boolean add(String op,String value){
                if(operations.size()>=32 || (op.equals("token") && (!operations.isEmpty() || value.isEmpty()))) return false;
                operations.add(op);if(op.equals("token"))token=value;return true;
            }
        }
        MethodInvocationTree parcelCall(TreePath path) {
            if (!(path.getLeaf() instanceof MethodInvocationTree call) || !real(call)
                    || !(trees.getElement(path) instanceof ExecutableElement m)
                    || !(m.getEnclosingElement() instanceof TypeElement owner)
                    || !descriptor(owner.asType(),types,elements).equals("Landroid/os/Parcel;")) return null;
            return call;
        }
        String parcelSignature(TreePath path) {
            var m=(ExecutableElement)trees.getElement(path);
            return m.getSimpleName()+signature(m,types,elements);
        }
        boolean parcelReceiver(TreePath path,VariableElement slot) {
            if (!(path.getLeaf() instanceof MethodInvocationTree call) || !(call.getMethodSelect() instanceof MemberSelectTree select)) return false;
            var receiver=unparen(new TreePath(new TreePath(path,select),select.getExpression()));
            return receiver.getLeaf() instanceof IdentifierTree && slot.equals(trees.getElement(receiver));
        }
        String parcelToken(TreePath path) {
            path=unparen(path);Object value=null;
            if(path.getLeaf() instanceof LiteralTree lit)value=lit.getValue();
            else if(path.getLeaf() instanceof IdentifierTree && trees.getElement(path) instanceof VariableElement v)value=v.getConstantValue();
            return value instanceof String s && s.matches("[A-Za-z0-9_.$]{1,255}")?s:"";
        }
        boolean parcelValue(TreePath path) {
            path=unparen(path);
            if(path.getLeaf() instanceof LiteralTree)return true;
            return path.getLeaf() instanceof IdentifierTree && trees.getElement(path) instanceof VariableElement v
                && Set.of(ElementKind.LOCAL_VARIABLE,ElementKind.PARAMETER).contains(v.getKind());
        }
        // Тип объекта — доказательство номинального контракта, не формата его полей.
        String typedParcelable(TypeMirror type) {
            if(!(type instanceof DeclaredType declared) || type.getKind()!=TypeKind.DECLARED
                    || !(declared.asElement() instanceof TypeElement cls)
                    || cls.getKind()!=ElementKind.CLASS || !cls.getModifiers().contains(Modifier.FINAL)
                    || !cls.getTypeParameters().isEmpty() || !declared.getTypeArguments().isEmpty()
                    || !Set.of(NestingKind.TOP_LEVEL,NestingKind.MEMBER).contains(cls.getNestingKind()))return "";
            var parcelable=elements.getTypeElement("android.os.Parcelable");
            if(parcelable==null || !types.isSubtype(type,parcelable.asType()))return "";
            String d=descriptor(type,types,elements);
            return d.length()<=255 && d.matches("L[A-Za-z_$][A-Za-z0-9_$]*(/[A-Za-z_$][A-Za-z0-9_$]*)*;")
                    ?"typed_object["+d+"]":"";
        }
        String typedWrite(TreePath path) {
            var call=parcelCall(path);
            if(call==null || !parcelSignature(path).equals("writeTypedObject(Landroid/os/Parcelable;I)V")
                    || call.getArguments().size()!=2
                    || ((ExecutableElement)trees.getElement(path)).getModifiers().contains(Modifier.STATIC))return "";
            var value=unparen(new TreePath(path,call.getArguments().get(0)));
            var flags=unparen(new TreePath(path,call.getArguments().get(1)));
            if(!(value.getLeaf() instanceof IdentifierTree) || !(trees.getElement(value) instanceof VariableElement v)
                    || !Set.of(ElementKind.LOCAL_VARIABLE,ElementKind.PARAMETER).contains(v.getKind())
                    || !(flags.getLeaf() instanceof LiteralTree literal)
                    || !(literal.getValue() instanceof Integer flag) || !Set.of(0,1).contains(flag))return "";
            return typedParcelable(v.asType());
        }
        String typedRead(TreePath path) {
            var call=parcelCall(path);
            if(call==null || !parcelSignature(path).equals("readTypedObject(Landroid/os/Parcelable$Creator;)Landroid/os/Parcelable;")
                    || call.getArguments().size()!=1
                    || ((ExecutableElement)trees.getElement(path)).getModifiers().contains(Modifier.STATIC))return "";
            var arg=unparen(new TreePath(path,call.getArguments().get(0)));
            if(!(arg.getLeaf() instanceof MemberSelectTree select)
                    || !(trees.getElement(arg) instanceof VariableElement field) || field.getKind()!=ElementKind.FIELD
                    || !field.getSimpleName().contentEquals("CREATOR")
                    || !field.getModifiers().containsAll(Set.of(Modifier.PUBLIC,Modifier.STATIC,Modifier.FINAL))
                    || !(field.getEnclosingElement() instanceof TypeElement owner)
                    || !owner.equals(trees.getElement(new TreePath(arg,select.getExpression())))
                    || !(field.asType() instanceof DeclaredType creator)
                    || !descriptor(creator,types,elements).equals("Landroid/os/Parcelable$Creator;")
                    || creator.getTypeArguments().size()!=1
                    || !types.isSameType(creator.getTypeArguments().get(0),owner.asType()))return "";
            return typedParcelable(owner.asType());
        }
        TreePath parcelStatement(TreePath statement) {
            if(statement.getLeaf() instanceof ExpressionStatementTree e)return unparen(new TreePath(statement,e.getExpression()));
            if(statement.getLeaf() instanceof VariableTree v && v.getInitializer()!=null)return unparen(new TreePath(statement,v.getInitializer()));
            return null;
        }
        // Bundle evidence is only attached to one contiguous, closed Parcel operation.
        // Exact API owner, signature and receiver; one nested level, no aliases or default getters.
        record BundleGroup(int end,String operation) {}
        String bundleOperation(Map<String,String> fields) {
            var parts=new ArrayList<String>();
            for(var field:fields.entrySet())parts.add(field.getKey()+":"+field.getValue());
            return "bundle["+String.join(";",parts)+"]";
        }
        VariableElement bundleLocal(TreePath statement) {
            if (!(statement.getLeaf() instanceof VariableTree)
                    || !(trees.getElement(statement) instanceof VariableElement slot)
                    || slot.getKind()!=ElementKind.LOCAL_VARIABLE
                    || !slot.getModifiers().contains(Modifier.FINAL)
                    || !descriptor(slot.asType(),types,elements).equals("Landroid/os/Bundle;"))return null;
            return slot;
        }
        String bundleKey(TreePath path) {
            path=unparen(path);
            Object value=null;
            if(path.getLeaf() instanceof LiteralTree literal)value=literal.getValue();
            else if(path.getLeaf() instanceof IdentifierTree && trees.getElement(path) instanceof VariableElement v)
                value=v.getConstantValue();
            return value instanceof String s && s.matches("[A-Za-z0-9_.$-]{1,64}")?s:"";
        }
        boolean bundleField(TreePath path,VariableElement slot,boolean write,Map<String,String> fields) {
            if(path==null || !(path.getLeaf() instanceof MethodInvocationTree call) || !real(call)
                    || !parcelReceiver(path,slot)
                    || !(trees.getElement(path) instanceof ExecutableElement method)
                    || !(method.getEnclosingElement() instanceof TypeElement owner)
                    || !Set.of("Landroid/os/Bundle;","Landroid/os/BaseBundle;").contains(descriptor(owner.asType(),types,elements))
                    || call.getArguments().size()!=(write?2:1))return false;
            String sig=method.getSimpleName()+signature(method,types,elements);
            String kind=write?switch(sig){
                case "putString(Ljava/lang/String;Ljava/lang/String;)V"->"string";
                case "putInt(Ljava/lang/String;I)V"->"int";
                case "putLong(Ljava/lang/String;J)V"->"long";
                case "putFloat(Ljava/lang/String;F)V"->"float";
                case "putDouble(Ljava/lang/String;D)V"->"double";
                case "putBoolean(Ljava/lang/String;Z)V"->"boolean";
                case "putByte(Ljava/lang/String;B)V"->"byte";
                case "putShort(Ljava/lang/String;S)V"->"short";
                case "putChar(Ljava/lang/String;C)V"->"char";
                case "putStringArray(Ljava/lang/String;[Ljava/lang/String;)V"->"string_array";
                case "putIntArray(Ljava/lang/String;[I)V"->"int_array";
                case "putLongArray(Ljava/lang/String;[J)V"->"long_array";
                case "putFloatArray(Ljava/lang/String;[F)V"->"float_array";
                case "putDoubleArray(Ljava/lang/String;[D)V"->"double_array";
                case "putBooleanArray(Ljava/lang/String;[Z)V"->"boolean_array";
                case "putByteArray(Ljava/lang/String;[B)V"->"byte_array";
                case "putShortArray(Ljava/lang/String;[S)V"->"short_array";
                case "putCharArray(Ljava/lang/String;[C)V"->"char_array";
                default->"";
            }:switch(sig){
                case "getString(Ljava/lang/String;)Ljava/lang/String;"->"string";
                case "getInt(Ljava/lang/String;)I"->"int";
                case "getLong(Ljava/lang/String;)J"->"long";
                case "getFloat(Ljava/lang/String;)F"->"float";
                case "getDouble(Ljava/lang/String;)D"->"double";
                case "getBoolean(Ljava/lang/String;)Z"->"boolean";
                case "getByte(Ljava/lang/String;)B"->"byte";
                case "getShort(Ljava/lang/String;)S"->"short";
                case "getChar(Ljava/lang/String;)C"->"char";
                case "getStringArray(Ljava/lang/String;)[Ljava/lang/String;"->"string_array";
                case "getIntArray(Ljava/lang/String;)[I"->"int_array";
                case "getLongArray(Ljava/lang/String;)[J"->"long_array";
                case "getFloatArray(Ljava/lang/String;)[F"->"float_array";
                case "getDoubleArray(Ljava/lang/String;)[D"->"double_array";
                case "getBooleanArray(Ljava/lang/String;)[Z"->"boolean_array";
                case "getByteArray(Ljava/lang/String;)[B"->"byte_array";
                case "getShortArray(Ljava/lang/String;)[S"->"short_array";
                case "getCharArray(Ljava/lang/String;)[C"->"char_array";
                default->"";
            };
            String key=bundleKey(new TreePath(path,call.getArguments().get(0)));
            if(kind.isEmpty() || key.isEmpty() || fields.size()>=8 || fields.containsKey(key)
                    || (write && !parcelValue(new TreePath(path,call.getArguments().get(1)))))return false;
            fields.put(key,kind);return true;
        }
        VariableElement freshBundle(TreePath declaration) {
            var slot=bundleLocal(declaration);if(slot==null)return null;
            var init=parcelStatement(declaration);
            if(init==null || !(init.getLeaf() instanceof NewClassTree fresh) || fresh.getClassBody()!=null
                    || !fresh.getArguments().isEmpty() || !(trees.getElement(init) instanceof ExecutableElement ctor)
                    || !(ctor.getEnclosingElement() instanceof TypeElement owner)
                    || !descriptor(owner.asType(),types,elements).equals("Landroid/os/Bundle;")
                    || !signature(ctor,types,elements).equals("()V"))return null;
            return slot;
        }
        String nestedBundleKey(TreePath path,VariableElement parent,VariableElement child,boolean write) {
            if(path==null || !(path.getLeaf() instanceof MethodInvocationTree call) || !real(call)
                    || !parcelReceiver(path,parent) || !(trees.getElement(path) instanceof ExecutableElement method)
                    || method.getModifiers().contains(Modifier.STATIC)
                    || !(method.getEnclosingElement() instanceof TypeElement owner)
                    || !descriptor(owner.asType(),types,elements).equals("Landroid/os/Bundle;")
                    || call.getArguments().size()!=(write?2:1))return "";
            String sig=method.getSimpleName()+signature(method,types,elements);
            if(write) {
                if(!sig.equals("putBundle(Ljava/lang/String;Landroid/os/Bundle;)V"))return "";
                var arg=unparen(new TreePath(path,call.getArguments().get(1)));
                if(!(arg.getLeaf() instanceof IdentifierTree) || !child.equals(trees.getElement(arg)))return "";
            } else if(!sig.equals("getBundle(Ljava/lang/String;)Landroid/os/Bundle;"))return "";
            return bundleKey(new TreePath(path,call.getArguments().get(0)));
        }
        BundleGroup bundleWriteGroup(TreePath parent,List<? extends StatementTree> statements,int start,int limit,VariableElement parcel) {
            var slot=freshBundle(new TreePath(parent,statements.get(start)));if(slot==null)return null;
            var fields=new TreeMap<String,String>();int keys=0;
            // At most eight keys total; each child requires a declaration and attach call.
            for(int i=start+1;i<limit && i<=start+17;i++){
                var statement=new TreePath(parent,statements.get(i));
                var child=freshBundle(statement);
                if(child!=null) {
                    var inner=new TreeMap<String,String>();
                    boolean attached=false;
                    for(int j=i+1;j<limit && j<=start+17;j++){
                        if(!(statements.get(j) instanceof ExpressionStatementTree))return null;
                        var expr=parcelStatement(new TreePath(parent,statements.get(j)));
                        String key=nestedBundleKey(expr,slot,child,true);
                        if(!key.isEmpty()) {
                            if(fields.containsKey(key) || keys+inner.size()+1>8)return null;
                            fields.put(key,bundleOperation(inner));keys+=inner.size()+1;
                            i=j;attached=true;break;
                        }
                        if(!bundleField(expr,child,true,inner) || keys+inner.size()+1>8)return null;
                    }
                    if(!attached)return null;
                    continue;
                }
                if(!(statements.get(i) instanceof ExpressionStatementTree))return null;
                var path=parcelStatement(statement);
                var call=path==null?null:parcelCall(path);
                if(call!=null && parcelReceiver(path,parcel) && parcelSignature(path).equals("writeBundle(Landroid/os/Bundle;)V")
                        && call.getArguments().size()==1) {
                    var arg=unparen(new TreePath(path,call.getArguments().get(0)));
                    return arg.getLeaf() instanceof IdentifierTree && slot.equals(trees.getElement(arg))
                            ?new BundleGroup(i,bundleOperation(fields)):null;
                }
                if(!bundleField(path,slot,true,fields) || ++keys>8)return null;
            }
            return null;
        }
        BundleGroup bundleReadGroup(TreePath parent,List<? extends StatementTree> statements,int start,int limit) {
            var slot=bundleLocal(new TreePath(parent,statements.get(start)));
            if(slot==null)return new BundleGroup(start,"bundle");
            var fields=new TreeMap<String,String>();int end=start,keys=0;
            for(int i=start+1;i<limit && i<=start+8;i++){
                var statement=new TreePath(parent,statements.get(i));
                var path=parcelStatement(statement);
                var child=bundleLocal(statement);
                String key=child==null?"":nestedBundleKey(path,slot,child,false);
                if(!key.isEmpty()){
                    if(fields.containsKey(key) || keys>=8)break;
                    var inner=new TreeMap<String,String>();
                    int j=i+1;
                    for(;j<limit && j<=start+8 && keys+inner.size()+1<8;j++){
                        var expr=parcelStatement(new TreePath(parent,statements.get(j)));
                        if(!bundleField(expr,child,false,inner))break;
                    }
                    fields.put(key,bundleOperation(inner));keys+=inner.size()+1;
                    end=j-1;i=end;continue;
                }
                if(keys>=8 || !bundleField(path,slot,false,fields))break;
                keys++;end=i;
            }
            return new BundleGroup(end,fields.isEmpty()?"bundle":bundleOperation(fields));
        }
        record ParcelExchange(ParcelShape request,String reply) {}
        boolean freshParcel(TreePath blockPath,StatementTree stmt,VariableElement slot) {
            if (!(stmt instanceof VariableTree v) || !slot.equals(trees.getElement(new TreePath(blockPath,v))))return false;
            var init=parcelStatement(new TreePath(blockPath,v));
            return init!=null && parcelCall(init)!=null && parcelSignature(init).equals("obtain()Landroid/os/Parcel;")
                    && ((ExecutableElement)trees.getElement(init)).getModifiers().contains(Modifier.STATIC)
                    && ((MethodInvocationTree)init.getLeaf()).getMethodSelect() instanceof MemberSelectTree factory
                    && trees.getElement(new TreePath(new TreePath(init,factory),factory.getExpression())) instanceof TypeElement;
        }
        VariableElement parcelLocal(TreePath path) {
            return path.getLeaf() instanceof IdentifierTree && trees.getElement(path) instanceof VariableElement slot
                    && slot.getKind()==ElementKind.LOCAL_VARIABLE && slot.getModifiers().contains(Modifier.FINAL)
                    && descriptor(slot.asType(),types,elements).equals("Landroid/os/Parcel;") ? slot : null;
        }
        boolean addReply(List<String> ops,String op) {
            if(op.isEmpty() || ops.size()>=32 || (op.equals("exception") && !ops.isEmpty()))return false;
            ops.add(op);return true;
        }
        String replySequence(List<String> ops) {return ops.isEmpty()?"-":String.join(",",ops);}
        String clientReply(TreePath blockPath,List<? extends StatementTree> statements,int end,VariableElement data,VariableElement reply) {
            // Require a closed suffix; recycle is optional but terminal. No cursor changes or escaping aliases.
            if(statements.size()-end>323)return "";
            var ops=new ArrayList<String>();boolean cleanup=false;
            var recycled=new HashSet<VariableElement>();
            for(int i=end+1;i<statements.size();i++) {
                var stmt=statements.get(i);var path=parcelStatement(new TreePath(blockPath,stmt));
                var call=path==null?null:parcelCall(path);
                if(call==null)return "";
                String sig=parcelSignature(path);
                if(sig.equals("recycle()V") && stmt instanceof ExpressionStatementTree) {
                    var slot=parcelReceiver(path,reply)?reply:parcelReceiver(path,data)?data:null;
                    if(slot==null || !recycled.add(slot))return "";
                    cleanup=true;continue;
                }
                if(cleanup || !parcelReceiver(path,reply))return "";
                String typed=typedRead(path);
                if(!typed.isEmpty()){
                    if(!addReply(ops,typed))return "";
                    continue;
                }
                if(!call.getArguments().isEmpty())return "";
                String op=switch(sig){case "readInt()I"->"int";case "readString()Ljava/lang/String;"->"string";
                    case "readLong()J"->"long";
                    case "readFloat()F"->"float";
                    case "readDouble()D"->"double";
                    case "readBoolean()Z"->"boolean";
                    case "createIntArray()[I"->"int_array";
                    case "createLongArray()[J"->"long_array";
                    case "createFloatArray()[F"->"float_array";
                    case "createDoubleArray()[D"->"double_array";
                    case "createBooleanArray()[Z"->"boolean_array";
                    case "createByteArray()[B"->"byte_array";
                    case "createCharArray()[C"->"char_array";
                    case "createStringArray()[Ljava/lang/String;"->"string_array";
                    case "readBundle()Landroid/os/Bundle;"->"bundle";
                    case "readException()V"->stmt instanceof ExpressionStatementTree?"exception":"";default->"";};
                if(op.equals("bundle")) {
                    var group=bundleReadGroup(blockPath,statements,i,statements.size());
                    i=group.end();op=group.operation();
                }
                if(!addReply(ops,op))return "";
            }
            return replySequence(ops);
        }
        ParcelExchange clientParcel(MethodInvocationTree tx) {
            var path=getCurrentPath();var statement=path.getParentPath();
            if(!(statement.getLeaf() instanceof ExpressionStatementTree e) || e.getExpression()!=tx
                    || !(statement.getParentPath().getLeaf() instanceof BlockTree block)
                    || tx.getArguments().size()!=4)return null;
            var code=unparen(new TreePath(path,tx.getArguments().get(0)));
            if (!(code.getLeaf() instanceof LiteralTree) && !(code.getLeaf() instanceof IdentifierTree)
                    && !(code.getLeaf() instanceof MemberSelectTree select
                        && trees.getElement(new TreePath(code,select.getExpression())) instanceof TypeElement))return null;
            var data=parcelLocal(unparen(new TreePath(path,tx.getArguments().get(1))));
            var replyPath=unparen(new TreePath(path,tx.getArguments().get(2)));
            boolean noReply=replyPath.getLeaf().getKind()==Tree.Kind.NULL_LITERAL;
            var reply=noReply?null:parcelLocal(replyPath);
            var flags=unparen(new TreePath(path,tx.getArguments().get(3)));
            if(data==null || (!noReply && (reply==null || data.equals(reply)))
                    || !(flags.getLeaf() instanceof LiteralTree lit)
                    || !(noReply?Set.of(0,1):Set.of(0)).contains(lit.getValue()))return null;
            var statements=block.getStatements();int end=statements.indexOf(e),begin=-1,replyBegin=-1;
            var blockPath=statement.getParentPath();
            for(int i=0;i<end;i++) {
                if(freshParcel(blockPath,statements.get(i),data))begin=i;
                if(!noReply && freshParcel(blockPath,statements.get(i),reply))replyBegin=i;
            }
            if(begin<0 || (!noReply && (replyBegin<0 || Math.abs(begin-replyBegin)!=1)))return null;
            int first=noReply?begin:Math.max(begin,replyBegin);
            if(end-first>321)return null;
            var shape=new ParcelShape();
            for(int i=first+1;i<end;i++) {
                var group=bundleWriteGroup(blockPath,statements,i,end,data);
                if(group!=null){
                    if(!shape.add(group.operation(),""))return null;
                    i=group.end();continue;
                }
                if(!(statements.get(i) instanceof ExpressionStatementTree))return null;
                var write=parcelStatement(new TreePath(blockPath,statements.get(i)));
                var call=write==null?null:parcelCall(write);
                if(call==null || !parcelReceiver(write,data))return null;
                String typed=typedWrite(write);
                if(!typed.isEmpty()){
                    if(!shape.add(typed,""))return null;
                    continue;
                }
                if(call.getArguments().size()!=1)return null;
                var arg=new TreePath(write,call.getArguments().get(0));String sig=parcelSignature(write);
                if(sig.equals("writeInterfaceToken(Ljava/lang/String;)V")) {
                    if(!shape.add("token",parcelToken(arg)))return null;
                } else {
                    String op=switch(sig){case "writeInt(I)V"->"int";case "writeString(Ljava/lang/String;)V"->"string";
                        case "writeLong(J)V"->"long";
                        case "writeFloat(F)V"->"float";
                        case "writeDouble(D)V"->"double";
                        case "writeBoolean(Z)V"->"boolean";
                        case "writeIntArray([I)V"->"int_array";
                        case "writeLongArray([J)V"->"long_array";
                        case "writeFloatArray([F)V"->"float_array";
                        case "writeDoubleArray([D)V"->"double_array";
                        case "writeBooleanArray([Z)V"->"boolean_array";
                        case "writeByteArray([B)V"->"byte_array";
                        case "writeCharArray([C)V"->"char_array";
                        case "writeStringArray([Ljava/lang/String;)V"->"string_array";
                        case "writeBundle(Landroid/os/Bundle;)V"->"bundle";default->"";};
                    if(op.isEmpty() || !parcelValue(arg) || !shape.add(op,""))return null;
                }
            }
            return new ParcelExchange(shape,noReply?"none":clientReply(blockPath,statements,end,data,reply));
        }
        ParcelExchange serverParcel(TreePath casePath,CaseTree c,VariableElement data,VariableElement reply) {
            List<? extends StatementTree> statements;TreePath parent=casePath;
            if(c.getCaseKind()==CaseTree.CaseKind.RULE && c.getBody() instanceof BlockTree block) {
                statements=block.getStatements();parent=new TreePath(casePath,block);
            } else if(c.getCaseKind()==CaseTree.CaseKind.STATEMENT)statements=c.getStatements();
            else return null;
            if(statements.isEmpty() || statements.size()>641
                    || !(statements.get(statements.size()-1) instanceof ReturnTree ret)
                    || !(ret.getExpression() instanceof LiteralTree literal) || !(literal.getValue() instanceof Boolean success))return null;
            var shape=new ParcelShape();var ops=new ArrayList<String>();boolean writing=false;
            for(int i=0;i<statements.size()-1;i++) {
                var group=bundleWriteGroup(parent,statements,i,statements.size()-1,reply);
                if(group!=null){
                    writing=true;
                    if(!addReply(ops,group.operation()))return null;
                    i=group.end();continue;
                }
                var stmt=statements.get(i);var path=parcelStatement(new TreePath(parent,stmt));var call=path==null?null:parcelCall(path);
                if(call==null)return null;
                String sig=parcelSignature(path);
                if(!writing && parcelReceiver(path,data)) {
                    if(sig.equals("enforceInterface(Ljava/lang/String;)V") && stmt instanceof ExpressionStatementTree && call.getArguments().size()==1) {
                        if(!shape.add("token",parcelToken(new TreePath(path,call.getArguments().get(0)))))return null;
                    } else {
                        String typed=typedRead(path);
                        if(!typed.isEmpty()){
                            if(!shape.add(typed,""))return null;
                            continue;
                        }
                        String op=switch(sig){case "readInt()I"->"int";case "readString()Ljava/lang/String;"->"string";
                    case "readLong()J"->"long";
                    case "readFloat()F"->"float";
                    case "readDouble()D"->"double";
                    case "readBoolean()Z"->"boolean";
                    case "createIntArray()[I"->"int_array";
                    case "createLongArray()[J"->"long_array";
                    case "createFloatArray()[F"->"float_array";
                    case "createDoubleArray()[D"->"double_array";
                    case "createBooleanArray()[Z"->"boolean_array";
                    case "createByteArray()[B"->"byte_array";
                    case "createCharArray()[C"->"char_array";
                    case "createStringArray()[Ljava/lang/String;"->"string_array";
                    case "readBundle()Landroid/os/Bundle;"->"bundle";default->"";};
                        if(op.isEmpty() || !call.getArguments().isEmpty())return null;
                        if(op.equals("bundle")){
                            var read=bundleReadGroup(parent,statements,i,statements.size()-1);
                            i=read.end();op=read.operation();
                        }
                        if(!shape.add(op,""))return null;
                    }
                } else if(parcelReceiver(path,reply) && stmt instanceof ExpressionStatementTree) {
                    writing=true;
                    String typed=typedWrite(path);
                    if(!typed.isEmpty()){
                        if(!addReply(ops,typed))return null;
                        continue;
                    }
                    String op=switch(sig){case "writeNoException()V"->"exception";case "writeInt(I)V"->"int";
                        case "writeString(Ljava/lang/String;)V"->"string";
                        case "writeLong(J)V"->"long";
                        case "writeFloat(F)V"->"float";
                        case "writeDouble(D)V"->"double";
                        case "writeBoolean(Z)V"->"boolean";
                        case "writeIntArray([I)V"->"int_array";
                        case "writeLongArray([J)V"->"long_array";
                        case "writeFloatArray([F)V"->"float_array";
                        case "writeDoubleArray([D)V"->"double_array";
                        case "writeBooleanArray([Z)V"->"boolean_array";
                        case "writeByteArray([B)V"->"byte_array";
                        case "writeCharArray([C)V"->"char_array";
                        case "writeStringArray([Ljava/lang/String;)V"->"string_array";
                        case "writeBundle(Landroid/os/Bundle;)V"->"bundle";default->"";};
                    if(op.equals("exception")) {if(!call.getArguments().isEmpty())return null;}
                    else if(call.getArguments().size()!=1 || !parcelValue(new TreePath(path,call.getArguments().get(0))))return null;
                    if(!addReply(ops,op))return null;
                } else return null;
            }
            return new ParcelExchange(shape,success?replySequence(ops):"");
        }
        // Only int literals and compiler-resolved constant variables, not arbitrary expressions.
        String transactionCode(TreePath path) {
            path=unparen(path);
            Object value=null;
            if (path.getLeaf() instanceof LiteralTree literal) value=literal.getValue();
            else if ((path.getLeaf() instanceof IdentifierTree || path.getLeaf() instanceof MemberSelectTree)
                    && trees.getElement(path) instanceof VariableElement variable) value=variable.getConstantValue();
            return value instanceof Integer i && i>=1 && i<=0x00ffffff ? Integer.toString(i) : "";
        }
        // A direct switch on the incoming transaction code, before any other statement.
        void binderTransactionCases(MethodTree node, Element element) {
            if (!calls || !clean || !(element instanceof ExecutableElement m)
                    || !(m.getEnclosingElement() instanceof TypeElement cls)
                    || !m.getSimpleName().contentEquals("onTransact")
                    || !signature(m,types,elements).equals("(ILandroid/os/Parcel;Landroid/os/Parcel;I)Z")) return;
            TypeElement binder=elements.getTypeElement("android.os.Binder");
            if (binder==null || !types.isSubtype(cls.asType(),binder.asType())
                    || !Set.of(NestingKind.TOP_LEVEL,NestingKind.MEMBER).contains(cls.getNestingKind())
                    || binder.getEnclosedElements().stream().noneMatch(e -> e instanceof ExecutableElement base
                        && base.getSimpleName().contentEquals("onTransact")
                        && signature(base,types,elements).equals("(ILandroid/os/Parcel;Landroid/os/Parcel;I)Z")
                        && elements.overrides(m,base,cls))) return;
            if (node.getBody()==null || node.getBody().getStatements().isEmpty()
                    || !(node.getBody().getStatements().get(0) instanceof SwitchTree sw)) return;
            var switchPath=new TreePath(new TreePath(getCurrentPath(),node.getBody()),sw);
            var selector=unparen(new TreePath(switchPath,sw.getExpression()));
            if (!(selector.getLeaf() instanceof IdentifierTree) || !m.getParameters().get(0).equals(trees.getElement(selector))) return;
            for (var c:sw.getCases()) {
                var casePath=new TreePath(switchPath,c);
                for (var label:c.getExpressions()) {
                    if (!real(label)) continue;
                    String code=transactionCode(new TreePath(casePath,label));
                    if (!code.isEmpty()) {
                        var shape=serverParcel(casePath,c,m.getParameters().get(1),m.getParameters().get(2));
                        emit("binder_case",method,file,line(label),Long.toString(start(label)),code,shape==null?"":shape.request().sequence(),shape==null?"":shape.request().token,shape==null?"":shape.reply());
                    }
                }
            }
        }
        void binderClient(MethodInvocationTree node) {
            if (activeBinderParameter==null || method.isEmpty() || !real(node)
                    || !(node.getMethodSelect() instanceof MemberSelectTree select)
                    || !(trees.getElement(getCurrentPath()) instanceof ExecutableElement target)
                    || target.getModifiers().contains(Modifier.STATIC)
                    || !(target.getEnclosingElement() instanceof TypeElement api)) return;
            var receiver=unparen(new TreePath(new TreePath(getCurrentPath(),select),select.getExpression()));
            String owner=descriptor(api.asType(),types,elements),sig=signature(target,types,elements);
            String member=target.getSimpleName().toString(), mode="", cast="";
            if (receiver.getLeaf() instanceof IdentifierTree && activeBinderParameter.equals(trees.getElement(receiver))) {
                if (!owner.equals("Landroid/os/IBinder;") || !Set.of(
                        "getInterfaceDescriptor()Ljava/lang/String;","pingBinder()Z","isBinderAlive()Z",
                        "queryLocalInterface(Ljava/lang/String;)Landroid/os/IInterface;",
                        "transact(ILandroid/os/Parcel;Landroid/os/Parcel;I)Z",
                        "linkToDeath(Landroid/os/IBinder$DeathRecipient;I)V",
                        "unlinkToDeath(Landroid/os/IBinder$DeathRecipient;I)Z").contains(member+sig)) return;
                mode="parameter_api";
            } else {
                mode="direct_cast";
                if (receiver.getLeaf() instanceof IdentifierTree) {
                    if (!(trees.getElement(receiver) instanceof VariableElement local)
                            || local.getKind()!=ElementKind.LOCAL_VARIABLE || !local.getModifiers().contains(Modifier.FINAL)
                            || !local.getEnclosingElement().equals(activeBinderParameter.getEnclosingElement())) return;
                    var declaration=trees.getPath(local);
                    if (declaration==null || !(declaration.getLeaf() instanceof VariableTree v) || v.getInitializer()==null) return;
                    receiver=unparen(new TreePath(declaration,v.getInitializer()));mode="final_local_cast";
                }
                if (!(receiver.getLeaf() instanceof TypeCastTree c)) return;
                var argument=unparen(new TreePath(receiver,c.getExpression()));
                if (!(argument.getLeaf() instanceof IdentifierTree) || !activeBinderParameter.equals(trees.getElement(argument))) return;
                var type=trees.getTypeMirror(new TreePath(receiver,c.getType()));
                TypeElement binder=elements.getTypeElement("android.os.Binder");
                if (!(type instanceof DeclaredType declared) || !(declared.asElement() instanceof TypeElement cls)
                        || binder==null || !types.isSubtype(type,binder.asType()) || cls.getKind()!=ElementKind.CLASS
                        || !cls.getTypeParameters().isEmpty() || !Set.of(NestingKind.TOP_LEVEL,NestingKind.MEMBER).contains(cls.getNestingKind())
                        || !cls.equals(api) || cls.equals(binder)) return;
                cast=descriptor(type,types,elements);
                if (cast.isEmpty() || !cast.equals(owner)) return;
            }
            if (owner.isEmpty() || sig.isEmpty()) return;
            String id=declarations.getOrDefault(target,"external:"+owner+"->"+member+sig);
            String code=mode.equals("parameter_api") && member.equals("transact")
                    ? transactionCode(new TreePath(getCurrentPath(),node.getArguments().get(0))) : "";
            var shape=code.isEmpty()?null:clientParcel(node);
            emit("binder_client",method,id,file,line(node),Long.toString(start(node)),mode,cast,code,shape==null?"":shape.request().sequence(),shape==null?"":shape.request().token,shape==null?"":shape.reply());
        }
        void call(Tree node, String label) {
            if (!calls || method.isEmpty() || !real(node)) return;
            Element e = trees.getElement(getCurrentPath());
            String target = e == null ? null : declarations.get(e);
            String status = target == null ? "unresolved" : clean ? "resolved" : "inferred";
            String external = "";
            if (target == null && e instanceof ExecutableElement m && m.getEnclosingElement() instanceof TypeElement t) {
                String d = descriptor(t.asType(), types, elements), sig = signature(m, types, elements);
                if (!d.isEmpty() && !sig.isEmpty()) {
                    external = d + "->" + m.getSimpleName() + sig;
                    status = clean ? "resolved_external" : "inferred_external";
                }
            }
            emit("call", method, target == null ? "" : target, file, line(node), Long.toString(start(node)), status, external, label);
        }
        // Только чистая компиляция, точный Android API и конкретный final source class.
        // Идентичность декларации переменной не доказывает идентичность runtime-объекта.
        void connection(MethodInvocationTree node) {
            if (!calls || !clean || method.isEmpty() || !real(node)) return;
            if (!(trees.getElement(getCurrentPath()) instanceof ExecutableElement m)
                    || !(m.getEnclosingElement() instanceof TypeElement api)) return;
            String d = descriptor(api.asType(), types, elements);
            if (!Set.of("Landroid/content/Context;", "Landroid/content/ContextWrapper;",
                        "Landroid/app/Activity;").contains(d)) return;
            String op = m.getSimpleName().toString(), sig = signature(m, types, elements);
            int index;
            if (op.equals("bindService") && sig.equals("(Landroid/content/Intent;Landroid/content/ServiceConnection;I)Z")
                    && node.getArguments().size() == 3) index = 1;
            else if (op.equals("unbindService") && sig.equals("(Landroid/content/ServiceConnection;)V")
                    && node.getArguments().size() == 1) index = 0;
            else return;
            ExpressionTree arg = node.getArguments().get(index);
            if (!(arg instanceof IdentifierTree)
                    && !(arg instanceof MemberSelectTree select && select.getExpression() instanceof IdentifierTree ident
                         && ident.getName().contentEquals("this"))) return;
            var argPath = new TreePath(getCurrentPath(), arg);
            if (!(trees.getElement(argPath) instanceof VariableElement variable)) return;
            if (!Set.of(ElementKind.LOCAL_VARIABLE, ElementKind.PARAMETER, ElementKind.FIELD).contains(variable.getKind())) return;
            TypeMirror type = variable.asType();
            var declaration = trees.getPath(variable);
            TypeElement cls = null;
            // final variable with a direct anonymous initializer; never follow aliases or constructors.
            if (variable.getModifiers().contains(Modifier.FINAL) && declaration != null
                    && declaration.getLeaf() instanceof VariableTree v
                    && v.getInitializer() instanceof NewClassTree init && init.getClassBody()!=null
                    && (variable.getKind()==ElementKind.LOCAL_VARIABLE
                        || (variable.getKind()==ElementKind.FIELD && owner.equals(declarations.get(variable.getEnclosingElement()))))) {
                var path = new TreePath(new TreePath(declaration,init),init.getClassBody());
                if (trees.getElement(path) instanceof TypeElement candidate
                        && candidate.getNestingKind()==NestingKind.ANONYMOUS
                        && candidate.getInterfaces().stream().anyMatch(it -> descriptor(it,types,elements).equals("Landroid/content/ServiceConnection;"))) {
                    cls=candidate;type=candidate.asType();
                }
            }
            if (cls==null) {
                if (!(type instanceof DeclaredType declared) || !(declared.asElement() instanceof TypeElement named)
                        || named.getKind()!=ElementKind.CLASS || !named.getModifiers().contains(Modifier.FINAL)
                        || !named.getTypeParameters().isEmpty()
                        || !Set.of(NestingKind.TOP_LEVEL,NestingKind.MEMBER).contains(named.getNestingKind())) return;
                cls=named;
            }
            TypeElement iface = elements.getTypeElement("android.content.ServiceConnection");
            String target = declarations.get(cls);
            if (iface == null || target == null || !types.isAssignable(type, iface.asType())) return;
            String slot = "", slotKind = "";
            if (variable.getModifiers().contains(Modifier.FINAL) && declaration != null
                    && !variable.getModifiers().contains(Modifier.STATIC)
                    && (variable.getKind() != ElementKind.FIELD
                        || owner.equals(declarations.get(variable.getEnclosingElement())))) {
                var u = declaration.getCompilationUnit();
                long pos = trees.getSourcePositions().getStartPosition(u, declaration.getLeaf());
                Path p = Path.of(u.getSourceFile().toUri()).normalize();
                if (pos >= 0 && p.startsWith(root)) {
                    slot = root.relativize(p).toString().replace(File.separatorChar, '/') + "#" + pos;
                    slotKind = variable.getKind().name().toLowerCase(Locale.ROOT);
                }
            }
            emit("connection", method, target, file, line(node), Long.toString(start(node)),
                    op, slot, slotKind);
            // Only the enclosing instance is an admissible Context receiver.
            if (slotKind.equals("field") && !slot.isEmpty() && sameThis(node,api,variable)) {
                long pos=trees.getSourcePositions().getStartPosition(declaration.getCompilationUnit(),declaration.getLeaf());
                emit("connection_scope",method,owner,file,line(node),Long.toString(start(node)),op,Long.toString(pos));
            }
        }
        boolean sameThis(MethodInvocationTree node, TypeElement api, VariableElement variable) {
            var select=node.getMethodSelect();
            if (!(select instanceof IdentifierTree)
                    && !(select instanceof MemberSelectTree member && member.getExpression() instanceof IdentifierTree ident
                         && ident.getName().contentEquals("this"))) return false;
            for (TreePath path=getCurrentPath();path!=null;path=path.getParentPath()) {
                if (path.getLeaf() instanceof MethodTree) {
                    if (!(trees.getElement(path) instanceof ExecutableElement m)
                            || m.getModifiers().contains(Modifier.STATIC)
                            || !(m.getEnclosingElement() instanceof TypeElement cls)) return false;
                    return cls.equals(variable.getEnclosingElement()) && owner.equals(declarations.get(cls))
                        && Set.of(NestingKind.TOP_LEVEL,NestingKind.MEMBER).contains(cls.getNestingKind())
                        && types.isSubtype(cls.asType(),api.asType());
                }
            }
            return false;
        }
        // Compiler-selected Android API and direct resource/fragment expressions, not runtime state.
        void screenCall(MethodInvocationTree node) {
            if (!calls || !clean || method.isEmpty() || !real(node)
                    || !(trees.getElement(getCurrentPath()) instanceof ExecutableElement m)
                    || !(m.getEnclosingElement() instanceof TypeElement api)) return;
            String d=descriptor(api.asType(),types,elements), op=m.getSimpleName().toString();
            String sig=signature(m,types,elements), resourceKind="", resourceOwner="", resource="";
            String fragment="", fragmentEvidence="";
            int resourceIndex=-1, fragmentIndex=-1;
            var args=node.getArguments();
            if (Set.of("Landroid/app/Activity;","Landroidx/appcompat/app/AppCompatActivity;",
                       "Landroidx/activity/ComponentActivity;").contains(d)
                    && op.equals("setContentView") && sig.equals("(I)V") && args.size()==1) {
                resourceKind="layout"; resourceIndex=0;
            } else if (d.equals("Landroid/view/LayoutInflater;") && op.equals("inflate")
                    && (sig.equals("(ILandroid/view/ViewGroup;)Landroid/view/View;") && args.size()==2
                        || sig.equals("(ILandroid/view/ViewGroup;Z)Landroid/view/View;") && args.size()==3)) {
                resourceKind="layout"; resourceIndex=0;
            } else if (Set.of("Landroid/app/FragmentTransaction;","Landroidx/fragment/app/FragmentTransaction;").contains(d)) {
                String fd=d.equals("Landroid/app/FragmentTransaction;")?"Landroid/app/Fragment;":"Landroidx/fragment/app/Fragment;";
                String str="Ljava/lang/String;";
                if (Set.of("add","replace").contains(op) &&
                        (sig.equals("(I"+fd+")"+d) && args.size()==2
                         || sig.equals("(I"+fd+str+")"+d) && args.size()==3)) {
                    resourceKind="id";resourceIndex=0;fragmentIndex=1;
                } else if (op.equals("add") && sig.equals("("+fd+str+")"+d) && args.size()==2) {
                    fragmentIndex=0;
                } else if (Set.of("remove","show","hide","attach","detach").contains(op)
                        && sig.equals("("+fd+")"+d) && args.size()==1) {
                    fragmentIndex=0;
                } else return;
            } else return;
            if (resourceIndex>=0) {
                var arg=args.get(resourceIndex);
                if ((arg instanceof IdentifierTree || arg instanceof MemberSelectTree)
                        && trees.getElement(new TreePath(getCurrentPath(),arg)) instanceof VariableElement v
                        && v.getKind()==ElementKind.FIELD && v.getModifiers().contains(Modifier.STATIC)
                        && v.asType().getKind()==TypeKind.INT
                        && v.getEnclosingElement() instanceof TypeElement group
                        && group.getSimpleName().contentEquals(resourceKind)
                        && group.getEnclosingElement() instanceof TypeElement r
                        && r.getSimpleName().contentEquals("R") && r.getNestingKind()==NestingKind.TOP_LEVEL
                        && v.getSimpleName().toString().matches("[A-Za-z_][A-Za-z0-9_]{0,127}")) {
                    resourceOwner=descriptor(r.asType(),types,elements);resource=v.getSimpleName().toString();
                    if (!resourceOwner.matches("L(?:[A-Za-z_$][A-Za-z0-9_$]*/)+R;")) { resourceOwner="";resource=""; }
                }
            }
            if (fragmentIndex>=0) {
                var arg=args.get(fragmentIndex);
                TypeMirror type=trees.getTypeMirror(new TreePath(getCurrentPath(),arg));
                if (type instanceof DeclaredType dt && dt.asElement() instanceof TypeElement cls
                        && Set.of(NestingKind.TOP_LEVEL,NestingKind.MEMBER).contains(cls.getNestingKind())) {
                    fragment=descriptor(type,types,elements);
                    fragmentEvidence=arg instanceof NewClassTree init && init.getClassBody()==null?"direct_new":"static_type";
                }
            }
            // Inventory exact API calls even if a resource or fragment expression is opaque.
            emit("screen_call",method,file,line(node),Long.toString(start(node)),Long.toString(trees.getSourcePositions().getEndPosition(unit,node)),d,op,sig,
                    resourceKind,resourceOwner,resource,fragment,fragmentEvidence);
        }
        // Direct fluent chain only: no aliases, assignment flow or runtime dispatch assumptions.
        TreePath screenReceiver(TreePath path) {
            if (!(path.getLeaf() instanceof MethodInvocationTree call)
                    || !(call.getMethodSelect() instanceof MemberSelectTree select)) return null;
            return new TreePath(new TreePath(path,select),select.getExpression());
        }
        boolean screenThis(TreePath path, TypeElement api) {
            TreePath receiver=screenReceiver(path);
            if (receiver!=null && (!(receiver.getLeaf() instanceof IdentifierTree i) || !i.getName().contentEquals("this"))) return false;
            for (TreePath p=path;p!=null;p=p.getParentPath()) {
                if (p.getLeaf() instanceof MethodTree) {
                    return trees.getElement(p) instanceof ExecutableElement m
                        && !m.getModifiers().contains(Modifier.STATIC)
                        && m.getEnclosingElement() instanceof TypeElement cls
                        && types.isSubtype(cls.asType(),api.asType());
                }
            }
            return false;
        }
        void screenTransaction(MethodInvocationTree terminal) {
            if (!calls || !clean || method.isEmpty() || !real(terminal)
                    || !(trees.getElement(getCurrentPath()) instanceof ExecutableElement commit)
                    || !(commit.getEnclosingElement() instanceof TypeElement api)) return;
            String tx=descriptor(api.asType(),types,elements), op=commit.getSimpleName().toString();
            boolean platform=tx.equals("Landroid/app/FragmentTransaction;");
            if (!platform && !tx.equals("Landroidx/fragment/app/FragmentTransaction;")) return;
            if (!terminal.getArguments().isEmpty() || !(Set.of("commit","commitAllowingStateLoss").contains(op)
                    && signature(commit,types,elements).equals("()I") || Set.of("commitNow","commitNowAllowingStateLoss").contains(op)
                    && signature(commit,types,elements).equals("()V"))) return;
            String prefix=platform?"Landroid/app/":"Landroidx/fragment/app/";
            String fm=prefix+"FragmentManager;", fd=prefix+"Fragment;", str="Ljava/lang/String;";
            var steps=new ArrayList<String>();boolean back=false;
            TreePath p=screenReceiver(getCurrentPath());long beginEnd=-1;
            String getterOwner="", getter="", receiver="unknown";
            for (int i=0;i<33 && p!=null;i++) {
                if (!(p.getLeaf() instanceof MethodInvocationTree call) || !real(call)
                        || !(trees.getElement(p) instanceof ExecutableElement m)
                        || !(m.getEnclosingElement() instanceof TypeElement cls)) return;
                String d=descriptor(cls.asType(),types,elements), name=m.getSimpleName().toString(), sig=signature(m,types,elements);
                if (d.equals(fm) && name.equals("beginTransaction") && sig.equals("()"+tx) && call.getArguments().isEmpty()) {
                    beginEnd=trees.getSourcePositions().getEndPosition(unit,call);
                    TreePath manager=screenReceiver(p);
                    if (manager!=null && manager.getLeaf() instanceof MethodInvocationTree access
                            && access.getArguments().isEmpty() && trees.getElement(manager) instanceof ExecutableElement g
                            && g.getEnclosingElement() instanceof TypeElement gc && signature(g,types,elements).equals("()"+fm)) {
                        String gd=descriptor(gc.asType(),types,elements), gn=g.getSimpleName().toString();
                        if (gd.equals(fd) && (Set.of("getChildFragmentManager","getFragmentManager").contains(gn)
                                || !platform && Set.of("getParentFragmentManager","requireFragmentManager").contains(gn))
                                || platform && gd.equals("Landroid/app/Activity;") && gn.equals("getFragmentManager")
                                || !platform && gd.equals("Landroidx/fragment/app/FragmentActivity;") && gn.equals("getSupportFragmentManager")) {
                            getterOwner=gd;getter=gn;receiver=screenThis(manager,gc)?"this":"other_or_implicit";
                        }
                    }
                    break;
                }
                if (!d.equals(tx)) return;
                if (name.equals("addToBackStack") && sig.equals("("+str+")"+tx) && call.getArguments().size()==1 && !back) back=true;
                else if ((Set.of("add","replace").contains(name) && Set.of("(I"+fd+")"+tx,"(I"+fd+str+")"+tx).contains(sig))
                        || name.equals("add") && sig.equals("("+fd+str+")"+tx)
                        || Set.of("remove","show","hide","attach","detach").contains(name) && sig.equals("("+fd+")"+tx)) {
                    if (start(call)!=start(terminal)) return;
                    steps.add(Long.toString(trees.getSourcePositions().getEndPosition(unit,call)));
                } else return;
                p=screenReceiver(p);
            }
            if (beginEnd<=start(terminal) || steps.isEmpty() || steps.size()>32) return;
            Collections.reverse(steps);
            emit("screen_transaction",method,file,line(terminal),Long.toString(start(terminal)),
                    Long.toString(trees.getSourcePositions().getEndPosition(unit,terminal)),Long.toString(beginEnd),tx,
                    getterOwner,getter,receiver,op,back?"requested":"not_in_chain",String.join(",",steps));
        }
        // A fresh local transaction, followed by consecutive direct calls on the same symbol.
        // No alias, assignment, escape, conditional or unknown intermediate statement is followed.
        boolean screenLocalArgument(TreePath path, VariableElement slot, int depth) {
            if (depth>8 || trees.getElement(path)==slot) return false;
            Tree arg=path.getLeaf();
            if (arg instanceof IdentifierTree || arg instanceof LiteralTree) return true;
            if (arg instanceof MemberSelectTree select)
                return screenLocalArgument(new TreePath(path,select.getExpression()),slot,depth+1);
            if (arg instanceof ParenthesizedTree paren)
                return screenLocalArgument(new TreePath(path,paren.getExpression()),slot,depth+1);
            if (arg instanceof NewClassTree init && init.getClassBody()==null && init.getEnclosingExpression()==null
                    && init.getArguments().size()<=16) {
                for (var a:init.getArguments())
                    if (!screenLocalArgument(new TreePath(path,a),slot,depth+1)) return false;
                return true;
            }
            return false;
        }
        void screenLocalTransactions(BlockTree block) {
            if (!calls || !clean || method.isEmpty()) return;
            var stmts=block.getStatements();
            for (int i=0;i<stmts.size();i++) {
                if (!(stmts.get(i) instanceof VariableTree var) || !real(var)
                        || !(var.getInitializer() instanceof MethodInvocationTree begin) || !real(begin)) continue;
                var decl=new TreePath(getCurrentPath(),var);
                if (!(trees.getElement(decl) instanceof VariableElement slot) || slot.getKind()!=ElementKind.LOCAL_VARIABLE) continue;
                var bp=new TreePath(decl,begin);
                if (!(trees.getElement(bp) instanceof ExecutableElement bm) || !(bm.getEnclosingElement() instanceof TypeElement bc)) continue;
                String tx=descriptor(slot.asType(),types,elements);
                boolean platform=tx.equals("Landroid/app/FragmentTransaction;");
                if (!platform && !tx.equals("Landroidx/fragment/app/FragmentTransaction;")) continue;
                String prefix=platform?"Landroid/app/":"Landroidx/fragment/app/";
                String fm=prefix+"FragmentManager;", fd=prefix+"Fragment;", str="Ljava/lang/String;";
                if (!descriptor(bc.asType(),types,elements).equals(fm) || !bm.getSimpleName().contentEquals("beginTransaction")
                        || !signature(bm,types,elements).equals("()"+tx) || !begin.getArguments().isEmpty()) continue;
                String getterOwner="",getter="",receiver="unknown";
                TreePath manager=screenReceiver(bp);
                if (manager!=null && manager.getLeaf() instanceof MethodInvocationTree access
                        && access.getArguments().isEmpty() && trees.getElement(manager) instanceof ExecutableElement g
                        && g.getEnclosingElement() instanceof TypeElement gc && signature(g,types,elements).equals("()"+fm)) {
                    String gd=descriptor(gc.asType(),types,elements),gn=g.getSimpleName().toString();
                    if (gd.equals(fd) && (Set.of("getChildFragmentManager","getFragmentManager").contains(gn)
                            || !platform && Set.of("getParentFragmentManager","requireFragmentManager").contains(gn))
                            || platform && gd.equals("Landroid/app/Activity;") && gn.equals("getFragmentManager")
                            || !platform && gd.equals("Landroidx/fragment/app/FragmentActivity;") && gn.equals("getSupportFragmentManager")) {
                        getterOwner=gd;getter=gn;receiver=screenThis(manager,gc)?"this":"other_or_implicit";
                    }
                }
                var steps=new ArrayList<String>();boolean back=false;
                long beginEnd=trees.getSourcePositions().getEndPosition(unit,begin);
                for (int j=i+1;j<stmts.size() && j-i<=34;j++) {
                    if (!(stmts.get(j) instanceof ExpressionStatementTree stmt)
                            || !(stmt.getExpression() instanceof MethodInvocationTree call) || !real(call)) break;
                    var cp=new TreePath(new TreePath(getCurrentPath(),stmt),call);
                    TreePath recv=screenReceiver(cp);
                    if (recv==null || !(recv.getLeaf() instanceof IdentifierTree) || trees.getElement(recv)!=slot
                            || !(trees.getElement(cp) instanceof ExecutableElement m) || !(m.getEnclosingElement() instanceof TypeElement cls)
                            || !descriptor(cls.asType(),types,elements).equals(tx)) break;
                    String op=m.getSimpleName().toString(),sig=signature(m,types,elements);
                    long end=trees.getSourcePositions().getEndPosition(unit,call);
                    if (call.getArguments().isEmpty() && (Set.of("commit","commitAllowingStateLoss").contains(op) && sig.equals("()I")
                            || Set.of("commitNow","commitNowAllowingStateLoss").contains(op) && sig.equals("()V"))) {
                        if (!steps.isEmpty() && steps.size()<=32)
                            emit("screen_local_transaction",method,file,line(call),Long.toString(start(var)),Long.toString(end),Long.toString(beginEnd),tx,
                                    getterOwner,getter,receiver,op,back?"requested":"not_in_chain",String.join(",",steps));
                        break;
                    }
                    boolean safe=true;
                    for (var a:call.getArguments()) if (!screenLocalArgument(new TreePath(cp,a),slot,0)) {safe=false;break;}
                    if (!safe) break;
                    if (op.equals("addToBackStack") && sig.equals("("+str+")"+tx) && call.getArguments().size()==1 && !back) back=true;
                    else if ((Set.of("add","replace").contains(op) && Set.of("(I"+fd+")"+tx,"(I"+fd+str+")"+tx).contains(sig))
                            || op.equals("add") && sig.equals("("+fd+str+")"+tx)
                            || Set.of("remove","show","hide","attach","detach").contains(op) && sig.equals("("+fd+")"+tx)) {
                        if (steps.size()>=32) break;
                        steps.add(start(call)+":"+end);
                    } else break;
                }
            }
        }
        @Override public Void visitBlock(BlockTree node, Void unused) {
            screenLocalTransactions(node);
            return super.visitBlock(node,unused);
        }
        @Override public Void visitMethodInvocation(MethodInvocationTree node, Void unused) {
            call(node, node.getMethodSelect().toString());
            connection(node);
            binderClient(node);
            screenCall(node);
            screenTransaction(node);
            return super.visitMethodInvocation(node, unused);
        }
        @Override public Void visitNewClass(NewClassTree node, Void unused) {
            call(node, node.getIdentifier().toString());
            return super.visitNewClass(node, unused);
        }
        // Ссылки на методы и lambda не являются доказательством непосредственного вызова.
        @Override public Void visitLambdaExpression(LambdaExpressionTree node, Void unused) { return null; }
    }

    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]).toAbsolutePath().normalize();
        List<Path> paths = Files.readAllLines(Path.of(args[1]), StandardCharsets.UTF_8).stream().map(root::resolve).toList();
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        if (compiler == null) throw new IllegalStateException("JDK required");
        var diagnostics = new DiagnosticCollector<JavaFileObject>();
        try (var fm = compiler.getStandardFileManager(diagnostics, Locale.ROOT, StandardCharsets.UTF_8)) {
            Path empty = Files.createTempDirectory(Path.of(args[2]), "classpath-");
            // Только явно выбранные каталоги классов; не загружаем зависимости из Gradle.
            var classpath = new ArrayList<Path>();
            classpath.add(empty);
            if (args.length > 3) {
                for (String entry : Files.readAllLines(Path.of(args[3]), StandardCharsets.UTF_8)) {
                    Path p = Path.of(entry);
                    if (!p.isAbsolute() || !Files.isDirectory(p)) throw new IllegalArgumentException("Invalid class directory");
                    classpath.add(p);
                }
            }
            fm.setLocationFromPaths(StandardLocation.CLASS_PATH, classpath);
            var task = (JavacTask) compiler.getTask(new StringWriter(), fm, diagnostics,
                List.of("-proc:none", "-implicit:none", "-sourcepath", empty.toString()),
                null, fm.getJavaFileObjectsFromPaths(paths));
            var units = new ArrayList<CompilationUnitTree>();
            task.parse().forEach(units::add);
            task.analyze(); // Не вызываем generate(), не запускаем код проекта.
            boolean clean = diagnostics.getDiagnostics().stream().noneMatch(d -> d.getKind() == Diagnostic.Kind.ERROR);
            emit("coverage", clean ? "complete" : "partial");
            for (var d : diagnostics.getDiagnostics()) {
                if (d.getKind() != Diagnostic.Kind.ERROR) continue;
                String file = d.getSource() == null ? "" : root.relativize(Path.of(d.getSource().toUri())).toString().replace(File.separatorChar, '/');
                emit("diagnostic", file, Long.toString(d.getLineNumber()), d.getCode());
            }
            var trees = Trees.instance(task);
            var declarations = new HashMap<Element, String>();
            for (boolean calls : new boolean[]{false, true})
                for (var unit : units)
                    new Scanner(trees, task.getTypes(), task.getElements(), unit, root, declarations, calls, clean).scan(unit, null);
        }
    }
}
