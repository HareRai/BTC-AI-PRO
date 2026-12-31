//go:build android && ntsjni

#include <jni.h>
#include <stdlib.h>
extern char *ResearchNtsProbe(void);
JNIEXPORT jstring JNICALL Java_org_btcaipro_ntslab_NtsInstrumentation_nativeSeries(JNIEnv *env, jclass klass) {
    (void)klass;
    char *output=ResearchNtsProbe();
    if (!output) return NULL;
    jstring result=(*env)->NewStringUTF(env,output);
    free(output);
    return result;
}
