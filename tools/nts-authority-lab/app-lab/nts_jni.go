//go:build android && ntsjni

package main

/*
#include <stdlib.h>
*/
import "C"
import "bytes"

//export ResearchNtsProbe
func ResearchNtsProbe() *C.char {
    var out bytes.Buffer
    _=runProbe(5,&out) // typed failure emitted, not process exit
    return C.CString(out.String())
}
