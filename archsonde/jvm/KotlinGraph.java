// SPDX-License-Identifier: GPL-3.0-only
// Адаптер K1: читаем PSI и BindingContext, не вызываем генерацию байткода.
import com.intellij.openapi.util.Disposer;
import com.intellij.psi.PsiElement;
import com.intellij.psi.PsiErrorElement;
import com.intellij.psi.util.PsiTreeUtil;
import org.jetbrains.kotlin.cli.common.CLIConfigurationKeys;
import org.jetbrains.kotlin.cli.common.config.ContentRootsKt;
import org.jetbrains.kotlin.cli.common.messages.MessageCollector;
import org.jetbrains.kotlin.cli.jvm.compiler.*;
import org.jetbrains.kotlin.cli.jvm.config.JvmContentRootsKt;
import org.jetbrains.kotlin.config.*;
import org.jetbrains.kotlin.descriptors.*;
import org.jetbrains.kotlin.load.kotlin.MethodSignatureMappingKt;
import org.jetbrains.kotlin.fileClasses.JvmFileClassUtil;
import org.jetbrains.kotlin.name.FqName;
import org.jetbrains.kotlin.diagnostics.Severity;
import org.jetbrains.kotlin.psi.*;
import org.jetbrains.kotlin.resolve.BindingContext;
import org.jetbrains.kotlin.resolve.DescriptorToSourceUtils;
import org.jetbrains.kotlin.resolve.DescriptorUtils;
import org.jetbrains.kotlin.resolve.calls.callUtil.CallUtilKt;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

class KotlinGraph {
    static int count = 0;
    static long bytes = 0;
    static void emit(String... values) {
        var line = new StringJoiner("\t");
        for (String s : values) line.add(Base64.getEncoder().encodeToString(s.getBytes(StandardCharsets.UTF_8)));
        String record = line.toString();
        bytes += record.length() + 1L;
        if (++count > 100000 || bytes > 16 * 1024 * 1024) throw new IllegalStateException("Kotlin output budget exceeded");
        System.out.println(record);
    }
    static String relative(Path root, KtFile file) {
        return root.relativize(Path.of(file.getVirtualFilePath())).toString().replace(File.separatorChar, '/');
    }
    static String line(KtFile file, PsiElement e) {
        var document = file.getViewProvider().getDocument();
        return document == null ? "0" : Integer.toString(document.getLineNumber(e.getTextOffset()) + 1);
    }
    static String key(Path root, KtFile file, PsiElement e) {
        return "kt:" + relative(root,file) + ":" + e.getTextOffset();
    }
    static boolean supported(PsiElement e) {
        return e.getParent() instanceof KtFile || e.getParent() instanceof KtClassBody;
    }
    /** Возвращаем только консервативную JVM-идентичность обычного метода класса. */
    static String[] jvmIdentity(CallableDescriptor callable, PsiElement source) {
        if (!(callable instanceof FunctionDescriptor function)
                || function instanceof ConstructorDescriptor || function.isSuspend()) return new String[]{"", "", ""};
        if (!(function.getContainingDeclaration() instanceof ClassDescriptor owner)) return new String[]{"", "", ""};
        if (function.getVisibility() != DescriptorVisibilities.PUBLIC
                && function.getVisibility() != DescriptorVisibilities.PROTECTED) return new String[]{"", "", ""};
        if (owner.getVisibility() != DescriptorVisibilities.PUBLIC
                && owner.getVisibility() != DescriptorVisibilities.PROTECTED) return new String[]{"", "", ""};
        if (owner.isValue() || hasValueClassType(function)) return new String[]{"", "", ""};
        if (function.getAnnotations().hasAnnotation(new FqName("kotlin.jvm.JvmName")))
            return new String[]{"", "", ""};
        if (source instanceof KtNamedFunction kt && hasJvmName(kt)) return new String[]{"", "", ""};
        try {
            String method = MethodSignatureMappingKt.computeJvmDescriptor(function, true, true);
            int split = method.indexOf('(');
            String internal = MethodSignatureMappingKt.getInternalName(owner);
            if (split <= 0 || internal == null || internal.isEmpty()) return new String[]{"", "", ""};
            return new String[]{"L" + internal + ";", method.substring(0, split), method.substring(split)};
        } catch (RuntimeException ex) {
            return new String[]{"", "", ""};
        }
    }
    /** Имя файлового JVM-класса — только кандидат для журналов, не JVM-сигнатура. */
    static String logOwnerCandidate(KtFile file, KtNamedDeclaration source, DeclarationDescriptor descriptor) {
        if (!(source instanceof KtNamedFunction function) || !(source.getParent() instanceof KtFile)
                || !(descriptor instanceof FunctionDescriptor d)
                || d.getVisibility() != DescriptorVisibilities.PUBLIC || d.isSuspend()
                || hasValueClassType(d) || hasJvmName(function)
                || d.getAnnotations().hasAnnotation(new FqName("kotlin.jvm.JvmName"))) return "";
        try {
            var info = JvmFileClassUtil.getFileClassInfoNoResolve(file);
            // Части multifile и синтетические методы требуют отдельного анализа байткода.
            if (info.getWithJvmMultifileClass()) return "";
            return info.getFileClassFqName().asString();
        } catch (RuntimeException ex) {
            return "";
        }
    }
    static boolean hasValueClassType(FunctionDescriptor function) {
        if (isValueClass(function.getReturnType())) return true;
        if (function.getExtensionReceiverParameter() != null && isValueClass(function.getExtensionReceiverParameter().getType())) return true;
        for (ValueParameterDescriptor parameter : function.getValueParameters())
            if (isValueClass(parameter.getType())) return true;
        return false;
    }
    static boolean isValueClass(org.jetbrains.kotlin.types.KotlinType type) {
        if (type == null) return false;
        DeclarationDescriptor descriptor = type.getConstructor().getDeclarationDescriptor();
        return descriptor instanceof ClassDescriptor klass && klass.isValue();
    }
    static boolean hasJvmName(KtNamedFunction function) {
        for (KtAnnotationEntry annotation : function.getAnnotationEntries()) {
            if (annotation.getShortName() != null && annotation.getShortName().asString().equals("JvmName")) return true;
        }
        return false;
    }
    public static void main(String[] args) throws Exception {
        String version = KotlinCompilerVersion.getVersion();
        if (!"1.9.0".equals(version)) throw new IllegalArgumentException("Kotlin compiler 1.9.0 required");
        Path root = Path.of(args[0]);
        var config = new CompilerConfiguration();
        config.put(CommonConfigurationKeys.MODULE_NAME, "archsonde_snapshot");
        config.put(CLIConfigurationKeys.MESSAGE_COLLECTOR_KEY, MessageCollector.Companion.getNONE());
        config.put(JVMConfigurationKeys.JDK_HOME, new File(System.getProperty("java.home")));
        JvmContentRootsKt.configureJdkClasspathRoots(config);
        for (String path : Files.readAllLines(Path.of(args[1]), StandardCharsets.UTF_8))
            ContentRootsKt.addKotlinSourceRoot(config, root.resolve(path).toString());
        for (String path : Files.readAllLines(Path.of(args[3]), StandardCharsets.UTF_8))
            JvmContentRootsKt.addJavaSourceRoot(config, root.resolve(path).toFile());
        for (String path : Files.readAllLines(Path.of(args[2]), StandardCharsets.UTF_8))
            JvmContentRootsKt.addJvmClasspathRoot(config, new File(path));
        var disposable = Disposer.newDisposable();
        try {
            var env = KotlinCoreEnvironment.createForProduction(disposable, config, EnvironmentConfigFiles.JVM_CONFIG_FILES);
            var analysis = KotlinToJVMBytecodeCompiler.INSTANCE.analyze(env);
            if (analysis != null && analysis.isError()) analysis.throwIfError();
            BindingContext context = analysis == null ? BindingContext.EMPTY : analysis.getBindingContext();
            boolean clean = analysis != null;
            for (var diagnostic : context.getDiagnostics().all()) {
                if (diagnostic.getSeverity() == Severity.ERROR && diagnostic.getPsiFile() instanceof KtFile f) {
                    clean = false;
                    emit("diagnostic", relative(root,f),line(f,diagnostic.getPsiElement()),diagnostic.getFactoryName());
                }
            }
            for (KtFile f : env.getSourceFiles()) for (var error : PsiTreeUtil.collectElementsOfType(f, PsiErrorElement.class)) {
                clean = false;
                emit("diagnostic",relative(root,f),line(f,error),"SYNTAX_ERROR");
            }
            emit("coverage",clean ? "clean" : "partial",version);
            final boolean resolved = clean;
            Map<PsiElement,String> ids = new IdentityHashMap<>();
            // Первый проход: только именованные объявления верхнего уровня и членов.
            for (KtFile f : env.getSourceFiles()) f.accept(new KtTreeVisitorVoid() {
                void declaration(KtNamedDeclaration e, String kind) {
                    if (!supported(e) || e.getName() == null) return;
                    PsiElement parent = e.getParent();
                    String parentId = parent instanceof KtFile ? "file:" + relative(root,f) : ids.get(parent.getParent());
                    if (parentId == null) return;
                    String id = key(root,f,e);
                    ids.put(e,id);
                    if (e instanceof KtClassOrObject) {
                        var descriptor = context.get(BindingContext.DECLARATION_TO_DESCRIPTOR, e);
                        String jvm = descriptor instanceof ClassDescriptor c
                            ? "L" + MethodSignatureMappingKt.getInternalName(c) + ";" : "";
                        emit(kind,id,e.getName(),relative(root,f),line(f,e),parentId,jvm);
                    } else {
                        var descriptor = context.get(BindingContext.DECLARATION_TO_DESCRIPTOR, e);
                        String[] identity = descriptor instanceof CallableDescriptor c ? jvmIdentity(c,e) : new String[]{"","",""};
                        emit(kind,id,e.getName(),relative(root,f),line(f,e),parentId,identity[0],identity[1],identity[2],logOwnerCandidate(f,e,descriptor));
                    }
                }
                @Override public void visitClassOrObject(KtClassOrObject e) {
                    declaration(e,"class"); super.visitClassOrObject(e);
                }
                @Override public void visitNamedFunction(KtNamedFunction e) {
                    declaration(e,"method"); super.visitNamedFunction(e);
                }
            });
            // Второй проход: компилятор выбирает декларацию, а не совпадение имени.
            for (KtFile f : env.getSourceFiles()) f.accept(new KtTreeVisitorVoid() {
                @Override public void visitCallExpression(KtCallExpression e) {
                    PsiElement parent=e.getParent();
                    while (parent != null && !(parent instanceof KtNamedFunction) && !(parent instanceof KtLambdaExpression) && !(parent instanceof KtClassOrObject) && !(parent instanceof KtProperty) && !(parent instanceof KtConstructor<?>) && !(parent instanceof KtParameter) && !(parent instanceof KtAnnotationEntry)) parent=parent.getParent();
                    String source=ids.get(parent);
                    if (source != null) {
                        var call=CallUtilKt.getResolvedCall(e, context);
                        String target="", label="", status="unresolved";
                        String[] identity = {"", "", ""};
                        if (call != null && call.getStatus().isSuccess()) {
                            var d=call.getResultingDescriptor().getOriginal();
                            PsiElement psi=DescriptorToSourceUtils.descriptorToDeclaration(d);
                            if (psi != null && ids.containsKey(psi) && psi instanceof KtNamedFunction) {
                                target=ids.get(psi); status=resolved?"resolved":"inferred";
                            } else {
                                label=DescriptorUtils.getFqName(d).asString();
                                identity=jvmIdentity(d,psi);
                                status=identity[0].isEmpty()?"unindexed_target":resolved?"resolved_external":"inferred_external";
                            }
                        }
                        // Не экспортируем выражения, аргументы или строковые литералы.
                        if (label.length()>4096) label="";
                        emit("call",source,target,relative(root,f),line(f,e),Integer.toString(e.getTextOffset()),status,label,identity[0],identity[1],identity[2]);
                    }
                    super.visitCallExpression(e);
                }
            });
        } finally { Disposer.dispose(disposable); }
    }
}
