//go:build android && ntsjni

package main

/*
#include <stdlib.h>
int research_active(void *ctx);
int research_row(void *ctx,const char *row);
*/
import "C"
import (
	"errors"
	"runtime"
	"unsafe"
)

type jniWriter struct{ ctx unsafe.Pointer }

func (w jniWriter) Write(p []byte) (int, error) {
	if len(p) == 0 || len(p) > 8192 {
		return 0, errors.New("invalid receipt length")
	}
	str := C.CString(string(p))
	defer C.free(unsafe.Pointer(str))
	if C.research_row(w.ctx, str) != 1 {
		return 0, errors.New("app receipt callback revoked")
	}
	return len(p), nil
}

//export ResearchNtsStream
func ResearchNtsStream(ctx unsafe.Pointer) C.int {
	// The borrowed JNI environment belongs to the synchronous native caller.
	// Never save it past this invocation or move Java callbacks to a goroutine.
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	if ctx == nil {
		return -1
	}
	active := func() bool { return C.research_active(ctx) == 1 }
	if err := runControlledProbe(9, jniWriter{ctx}, active); err != nil {
		return 1
	}
	return 0
}
