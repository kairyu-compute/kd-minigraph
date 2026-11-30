CC?=		cc
CFLAGS=		-g -Wall -Wc++-compat -std=c99 -O3
CPPFLAGS=
INCLUDES=
OBJS=		kalloc.o kthread.o algo.o sys.o kd_mg_io.o gfa-base.o gfa-io.o gfa-aug.o gfa-bbl.o gfa-ed.o \
			sketch.o misc.o bseq.o options.o shortk.o miniwfa.o \
			index.o lchain.o gchain1.o galign.o gcmisc.o map-algo.o cal_cov.o \
			format.o gmap.o ggsimple.o ggen.o asm-call.o
PROG=		minigraph
PROG_KD=	kd-minigraph
LIBS=		-lz -lpthread -lm

# Portable SIMD auto-detection (zero -march=native or -mcpu=native)
UNAME_M := $(shell uname -m 2>/dev/null || echo unknown)
ifeq ($(origin arm_neon), undefined)
ifeq ($(origin aarch64), undefined)
ifneq ($(filter arm64 aarch64,$(UNAME_M)),)
	arm_neon=1
	aarch64=1
else ifneq ($(filter armv7%,$(UNAME_M)),)
	arm_neon=1
endif
endif
endif

ifneq ($(aarch64),)
	arm_neon=1
endif

ifeq ($(arm_neon),)
ifneq ($(filter x86_64 amd64,$(UNAME_M)),)
	CFLAGS+=-msse4.1
endif
else
ifeq ($(aarch64),)
	CFLAGS+=-mfpu=neon
endif
endif

# Auto-detect libdeflate unless HAVE_LIBDEFLATE=0 is explicitly requested
LIBDEFLATE_CFLAGS=
LIBDEFLATE_LIBS=
ifeq ($(origin HAVE_LIBDEFLATE), undefined)
	ifeq ($(shell pkg-config --exists libdeflate 2>/dev/null && echo 1),1)
		HAVE_LIBDEFLATE=1
		LIBDEFLATE_CFLAGS:=$(shell pkg-config --cflags libdeflate 2>/dev/null)
		LIBDEFLATE_LIBS:=$(shell pkg-config --libs libdeflate 2>/dev/null)
	else ifneq ($(wildcard /opt/homebrew/include/libdeflate.h),)
		HAVE_LIBDEFLATE=1
		LIBDEFLATE_CFLAGS=-I/opt/homebrew/include
		LIBDEFLATE_LIBS=-L/opt/homebrew/lib -ldeflate
	else ifneq ($(wildcard /usr/local/include/libdeflate.h),)
		HAVE_LIBDEFLATE=1
		LIBDEFLATE_CFLAGS=-I/usr/local/include
		LIBDEFLATE_LIBS=-L/usr/local/lib -ldeflate
	else ifneq ($(wildcard /usr/include/libdeflate.h),)
		HAVE_LIBDEFLATE=1
		LIBDEFLATE_LIBS=-ldeflate
	else
		HAVE_LIBDEFLATE=0
	endif
else ifeq ($(HAVE_LIBDEFLATE),1)
	ifeq ($(shell pkg-config --exists libdeflate 2>/dev/null && echo 1),1)
		LIBDEFLATE_CFLAGS:=$(shell pkg-config --cflags libdeflate 2>/dev/null)
		LIBDEFLATE_LIBS:=$(shell pkg-config --libs libdeflate 2>/dev/null)
	else ifneq ($(wildcard /opt/homebrew/include/libdeflate.h),)
		LIBDEFLATE_CFLAGS=-I/opt/homebrew/include
		LIBDEFLATE_LIBS=-L/opt/homebrew/lib -ldeflate
	else ifneq ($(wildcard /usr/local/include/libdeflate.h),)
		LIBDEFLATE_CFLAGS=-I/usr/local/include
		LIBDEFLATE_LIBS=-L/usr/local/lib -ldeflate
	else
		LIBDEFLATE_LIBS=-ldeflate
	endif
endif

ifeq ($(HAVE_LIBDEFLATE),1)
	CPPFLAGS+=-DHAVE_LIBDEFLATE
	INCLUDES+=$(LIBDEFLATE_CFLAGS)
	LIBS+=$(LIBDEFLATE_LIBS)
endif

ifneq ($(asan),)
	CFLAGS+=-fsanitize=address
	LIBS+=-fsanitize=address -ldl
endif

.SUFFIXES:.c .o
.PHONY:all clean depend

.c.o:
		$(CC) -c $(CFLAGS) $(CPPFLAGS) $(INCLUDES) $< -o $@

all:$(PROG) $(PROG_KD)

minigraph:$(OBJS) main.o
		$(CC) $(CFLAGS) $^ -o $@ $(LIBS)

kd-minigraph:$(OBJS) main_kd.o
		$(CC) $(CFLAGS) $^ -o $@ $(LIBS)

main_kd.o:main.c mgpriv.h minigraph.h gfa.h gfa-priv.h sys.h ketopt.h kd_mg_io.h
		$(CC) -c $(CFLAGS) $(CPPFLAGS) -DKD_MINIGRAPH_BIN $(INCLUDES) main.c -o $@

clean:
		rm -fr gmon.out *.o a.out $(PROG) $(PROG_KD) *~ *.a *.dSYM

depend:
		(LC_ALL=C; export LC_ALL; makedepend -Y -- $(CFLAGS) $(DFLAGS) -- *.c)

# DO NOT DELETE

algo.o: kalloc.h algo.h miniwfa.h kvec-km.h ksort.h
asm-call.o: mgpriv.h minigraph.h gfa.h ggen.h bseq.h gfa-priv.h algo.h
bseq.o: bseq.h kvec-km.h kalloc.h kseq.h kd_mg_io.h
cal_cov.o: mgpriv.h minigraph.h gfa.h gfa-priv.h algo.h kalloc.h
format.o: kalloc.h mgpriv.h minigraph.h gfa.h
galign.o: mgpriv.h minigraph.h gfa.h kalloc.h miniwfa.h
gchain1.o: mgpriv.h minigraph.h gfa.h ksort.h khashl.h kalloc.h gfa-priv.h
gcmisc.o: mgpriv.h minigraph.h gfa.h kalloc.h
gfa-aug.o: gfa-priv.h gfa.h ksort.h
gfa-base.o: gfa-priv.h gfa.h kstring.h khashl.h kalloc.h ksort.h
gfa-bbl.o: gfa-priv.h gfa.h kalloc.h ksort.h kvec.h
gfa-ed.o: gfa-priv.h gfa.h kalloc.h ksort.h khashl.h kdq.h kvec-km.h
gfa-io.o: kstring.h gfa-priv.h gfa.h kseq.h kd_mg_io.h
ggen.o: kthread.h kalloc.h sys.h bseq.h ggen.h minigraph.h gfa.h mgpriv.h gfa-priv.h
ggsimple.o: mgpriv.h minigraph.h gfa.h gfa-priv.h kalloc.h bseq.h algo.h sys.h ggen.h kvec-km.h
gmap.o: kthread.h kalloc.h bseq.h sys.h mgpriv.h minigraph.h gfa.h gfa-priv.h
index.o: mgpriv.h minigraph.h gfa.h khashl.h kalloc.h kthread.h kvec-km.h sys.h
kalloc.o: kalloc.h
kd_mg_io.o: kd_mg_io.h kthread.h
kthread.o: kthread.h
lchain.o: mgpriv.h minigraph.h gfa.h kalloc.h krmq.h
main.o: mgpriv.h minigraph.h gfa.h gfa-priv.h sys.h ketopt.h kd_mg_io.h
map-algo.o: kalloc.h mgpriv.h minigraph.h gfa.h khashl.h ksort.h
miniwfa.o: miniwfa.h kalloc.h
misc.o: mgpriv.h minigraph.h gfa.h ksort.h
options.o: mgpriv.h minigraph.h gfa.h sys.h
shortk.o: mgpriv.h minigraph.h gfa.h ksort.h kavl.h algo.h khashl.h kalloc.h
sketch.o: kvec-km.h kalloc.h mgpriv.h minigraph.h gfa.h
sys.o: sys.h
