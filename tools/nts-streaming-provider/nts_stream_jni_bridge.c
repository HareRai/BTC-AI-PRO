//go:build android && ntsjni

#include <jni.h>
#include <stdlib.h>
extern int ResearchNtsStream(void *ctx);
extern int ResearchNtsStreamLong(void *ctx);
struct stream_context { JNIEnv *env; jobject callback; jmethodID row; jmethodID active; };
int research_active(void *ptr){
 struct stream_context *ctx=ptr;JNIEnv *e=ctx->env;
 if ((*e)->ExceptionCheck(e))return 0;
 jboolean result=(*e)->CallBooleanMethod(e,ctx->callback,ctx->active);
 return !(*e)->ExceptionCheck(e)&&result==JNI_TRUE;
}
int research_row(void *ptr,const char *row){
 struct stream_context *ctx=ptr;JNIEnv *e=ctx->env;
 if(!row||(*e)->ExceptionCheck(e))return 0;
 jstring value=(*e)->NewStringUTF(e,row);if(!value)return 0;
 jboolean ok=(*e)->CallBooleanMethod(e,ctx->callback,ctx->row,value);
 (*e)->DeleteLocalRef(e,value);
 return !(*e)->ExceptionCheck(e)&&ok==JNI_TRUE;
}
static jint stream(JNIEnv *e,jobject cb,int extended){
 if(!cb)return -1;
 jclass c=(*e)->GetObjectClass(e,cb);if(!c)return -1;
 jmethodID row=(*e)->GetMethodID(e,c,"onRow","(Ljava/lang/String;)Z");
 if(!row||(*e)->ExceptionCheck(e)){(*e)->DeleteLocalRef(e,c);return -1;}
 jmethodID active=(*e)->GetMethodID(e,c,"isActive","()Z");
 if(!active||(*e)->ExceptionCheck(e)){(*e)->DeleteLocalRef(e,c);return -1;}
 struct stream_context ctx={e,cb,row,active};
 jint rc=extended?ResearchNtsStreamLong(&ctx):ResearchNtsStream(&ctx);
 (*e)->DeleteLocalRef(e,c);return rc;
}


JNIEXPORT jint JNICALL Java_expo_modules_btclocalanalysis_NtsStreamingProvider_nativeStream(JNIEnv *e,jclass klass,jobject cb){
 (void)klass;return stream(e,cb,0);
}
JNIEXPORT jint JNICALL Java_expo_modules_btclocalanalysis_NtsStreamingProvider_nativeStreamLong(JNIEnv *e,jclass klass,jobject cb){
 (void)klass;return stream(e,cb,1);
}
