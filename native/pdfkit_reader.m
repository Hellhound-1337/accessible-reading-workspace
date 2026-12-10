#import <Foundation/Foundation.h>
#import <PDFKit/PDFKit.h>
#import <math.h>

static int fail(const char *message) {
    fprintf(stderr, "%s\n", message);
    return 2;
}

static NSArray *box(CGRect b) {
    if (!isfinite(b.origin.x) || !isfinite(b.origin.y) || !isfinite(b.size.width) ||
        !isfinite(b.size.height) || b.size.width <= 0 || b.size.height <= 0 ||
        fabs(b.origin.x) > 20000 || fabs(b.origin.y) > 20000 ||
        b.size.width > 20000 || b.size.height > 20000) return nil;
    return @[@(b.origin.x), @(b.origin.y), @(b.size.width), @(b.size.height)];
}

int main(void) {
    @autoreleasepool {
        NSData *data = [[NSFileHandle fileHandleWithStandardInput] readDataUpToLength:2097153 error:nil];
        if (!data || data.length < 8 || data.length > 2097152 ||
            memcmp(data.bytes, "%PDF-", 5) != 0) return fail("Expected a PDF file within the 2 MiB limit.");
        PDFDocument *pdf = [[PDFDocument alloc] initWithData:data];
        if (!pdf) return fail("PDFKit could not open this PDF.");
        if ([pdf isEncrypted] || [pdf isLocked]) return fail("Encrypted PDF files are not supported.");
        NSUInteger total = [pdf pageCount];
        if (!total || total > 24) return fail("PDF must contain 1–24 pages.");
        NSMutableArray *rows = [NSMutableArray array];
        NSMutableArray *skipped = [NSMutableArray array];
        NSUInteger textBytes = 0;
        for (NSUInteger i=0; i<total; i++) {
            PDFPage *page = [pdf pageAtIndex:i];
            if (!page || [page rotation] != 0) return fail("An unreadable or rotated PDF page is unsupported.");
            NSArray *crop = box([page boundsForBox:kPDFDisplayBoxCropBox]);
            if (!crop) return fail("Unsupported PDF CropBox.");
            NSString *text = [page string] ?: @"";
            NSUInteger start = rows.count;
            for (NSUInteger offset=0; offset<text.length;) {
                NSUInteger end=0, contents=0;
                [text getLineStart:NULL end:&end contentsEnd:&contents forRange:NSMakeRange(offset,0)];
                if (end<=offset || contents<offset) return fail("PDF text has unsupported line boundaries.");
                NSRange part=NSMakeRange(offset,contents-offset);
                NSString *line=[text substringWithRange:part];
                NSString *trim=[line stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
                offset=end;
                if (!trim.length) continue;
                if (rows.count>=1200 || line.length>2000) return fail("PDF native text exceeds the line limit.");
                textBytes += [line lengthOfBytesUsingEncoding:NSUTF8StringEncoding]+1;
                if (textBytes>262144) return fail("PDF native text exceeds 256 KiB.");
                PDFSelection *selected = [page selectionForRange:part];
                NSArray *bounds=selected ? box([selected boundsForPage:page]) : nil;
                [rows addObject:@{@"line":line,@"page":@(i+1),@"crop":crop,@"bounds":bounds ?: [NSNull null]}];
            }
            if (rows.count==start) [skipped addObject:@(i+1)];
        }
        if (!rows.count) return fail("No supported native text; OCR is not included.");
        NSDictionary *result=@{@"schema":@"a10-pdfkit-text-1",@"page_count":@(total),@"no_text_pages":skipped,@"lines":rows};
        NSError *error=nil;
        NSData *answer=[NSJSONSerialization dataWithJSONObject:result options:0 error:&error];
        if (!answer || answer.length>1048576) return fail("PDF extraction receipt exceeds the output cap.");
        [[NSFileHandle fileHandleWithStandardOutput] writeData:answer];
    }
    return 0;
}
