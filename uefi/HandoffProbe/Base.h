// Minimal types for the shared, statically checked DarwinBoot boot_args ABI.
typedef unsigned short UINT16;
typedef unsigned int UINT32;
typedef unsigned long long UINT64;
typedef char CHAR8;
#define STATIC_ASSERT _Static_assert
#define OFFSET_OF(TYPE, MEMBER) __builtin_offsetof(TYPE, MEMBER)
