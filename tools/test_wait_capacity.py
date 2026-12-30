# SPDX-License-Identifier: GPL-3.0-only
"""Verify that distinct Mesa waits registered within the thread budget all receive shutdown."""
from pathlib import Path
import sys
import subprocess
import tempfile

def program(s):
    begin = s.index('enum { WAITS')
    return """
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdio.h>
#include <unistd.h>
#include <assert.h>
""" + s[s.index('enum { THREADS'):s.index('static pthread_t threads')] + """
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static volatile bool over;
""" + s[begin:s.index('static bool threads_left', begin)] + """
enum { N = 65 };
struct task {
    pthread_mutex_t mu;
    pthread_cond_t cond;
    pthread_t thread;
    atomic_bool entered;
} tasks[N];
static void *run(void *ctx) {
    struct task *t = ctx;
    pthread_mutex_lock(&t->mu);
    atomic_store(&t->entered, true);
    for (;;) session_wait(&t->cond, &t->mu);
}
int main(void) {
    alarm(25);
    for (int i = 0; i < N; i++) {
        struct task *t = tasks+i;
        assert(!pthread_mutex_init(&t->mu,NULL));
        assert(!pthread_cond_init(&t->cond,NULL));
        assert(!pthread_create(&t->thread,NULL,run,t));
        while (!atomic_load(&t->entered)) usleep(50);
        // The first wait releases this mutex only after the registration attempt.
        assert(!pthread_mutex_lock(&t->mu));
        pthread_mutex_unlock(&t->mu);
    }
    int missing = 0;
    pthread_mutex_lock(&lock);
    over = true;
    for (int i = 0; i < N; i++) {
        bool found = false;
        for (int j = 0; j < WAITS; j++) found |= waits[j].cond == &tasks[i].cond;
        missing += !found;
    }
    pthread_mutex_unlock(&lock);
    wake_waits();
    for (int i = 0; i < N; i++) {
        struct task *t = tasks+i;
        if (missing) {
            pthread_mutex_lock(&t->mu);
            pthread_cond_signal(&t->cond);
            pthread_mutex_unlock(&t->mu);
        }
        assert(!pthread_join(t->thread,NULL));
        assert(!pthread_cond_destroy(&t->cond));
        assert(!pthread_mutex_destroy(&t->mu));
    }
    printf("workers=%d not_registered=%d fallback_enabled=%d joined=%d\\n", N,missing,!!missing,N);
    return !!missing;
}
"""
if __name__ == '__main__':
    source = program((Path(__file__).resolve().parents[1]/'wine/Session.m').read_text())
    if sys.argv[1:] == ['--emit']:
        print(source)
    else:
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / 'waits'
            subprocess.run(['cc','-x','c','-','-o',exe],input=source,text=True,check=True)
            subprocess.run([exe], check=True)
