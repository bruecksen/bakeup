String.prototype.width = function(font) {
    var f = font || '12px arial',
        o = $('<div></div>')
              .text(this)
              .css({'position': 'absolute', 'float': 'left', 'white-space': 'nowrap', 'visibility': 'hidden', 'font': f})
              .appendTo($('body')),
        w = o.width();

    o.remove();

    return w;
  }

let arrowWidth = 40;
$.fn.resizeselect = function(settings) {
    return this.each(function() {
        let maxWidth = 0;
        $(this).find('option').each(function() {
            let $this = $(this);
            // get font-weight, font-size, and font-family
            let style = window.getComputedStyle(this)
            let { fontWeight, fontSize, fontFamily } = style

            // create test element
            let text = $this.text();
            let $test = $('<div></div>')
              .text(text)
              .css({'position': 'absolute', 'float': 'left', 'white-space': 'nowrap', 'visibility': 'hidden', "font-size": fontSize, "font-weight": fontWeight, "font-family": fontFamily,})
              .appendTo($('body'));

            let width = $test.width();
            if (width > maxWidth) {
                maxWidth = width;
            }
            $test.remove();

            // set select width
            // $this.width(width + arrowWidth);
        });
        // console.log('maxWidth', maxWidth);
        $(this).width(maxWidth + arrowWidth);
    });
  };

$(document).ready(function() {
    $("select.resizeselect").resizeselect();
    showMessages();
    if (location.hash) {
        $("button[data-bs-target='" + location.hash + "']").tab("show");
    }
    $(document.body).on("click", "button[data-bs-toggle='tab']", function(event) {
        // The panes of the production day keep their hash themselves.
        if (this.closest(".day-tabs")) return;
        location.hash = this.getAttribute("data-bs-target");
    });
    // $("#customer-order-form-130").dirty();
    $(".customer-order-form").each(function(){
        console.log("preventLeaving", !$(this).hasClass('existing-order'));
        $(this).dirty({
            preventLeaving: $(this).hasClass('prevent-leaving'),
            leavingMessage: 'Du hast deinen Brotkorb noch nicht abgeschickt. Willst du wirklich die Seite verlassen?',
        });
    });
});

// The checkout and abo forms are sent once: a second submit while the first
// one is on its way, a double click on the order button, is dropped. The
// buttons must not get the disabled attribute here, the view tells create,
// update and cancel apart by the name of the clicked button and a disabled
// button is not posted.
document.addEventListener("submit", function(event) {
    var form = event.target;
    if (!form.classList || !form.classList.contains("customer-order-form") || event.defaultPrevented) return;
    if (form.dataset.submitting) {
        event.preventDefault();
        return;
    }
    form.dataset.submitting = "true";
    var button = event.submitter;
    if (button && button.tagName === "BUTTON") {
        button.classList.add("disabled", "is-submitting");
        button.setAttribute("aria-disabled", "true");
        var spinner = document.createElement("i");
        spinner.className = "submit-spinner fas fa-spinner fa-spin me-1";
        spinner.setAttribute("aria-hidden", "true");
        button.prepend(spinner);
    }
});
// The browser's back button can bring the page back as it was left, the form
// has to work again then.
window.addEventListener("pageshow", function() {
    document.querySelectorAll(".customer-order-form").forEach(function(form) {
        delete form.dataset.submitting;
        form.querySelectorAll("button.is-submitting").forEach(function(button) {
            button.classList.remove("disabled", "is-submitting");
            button.removeAttribute("aria-disabled");
        });
        form.querySelectorAll(".submit-spinner").forEach(function(spinner) {
            spinner.remove();
        });
    });
});

$(window).on("popstate", function() {
    var tabs = $("button[data-bs-toggle='tab']").not(".day-tabs button");
    var anchor = location.hash || tabs.first().attr("data-bs-target");
    tabs.filter("[data-bs-target='" + anchor + "']").tab("show");
});

var popoverTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="popover"]'))
var popoverList = popoverTriggerList.map(function (popoverTriggerEl) {
  return new bootstrap.Popover(popoverTriggerEl)
})


// Messages from the server, hidden again after a few seconds. A toast that
// was closed already isn't shown again.
function showMessages() {
    document.querySelectorAll("#messages .toast:not(.hide)").forEach(function(toastEl) {
        bootstrap.Toast.getOrCreateInstance(toastEl, {delay: 6000}).show();
    });
}

// The drawer of the sidebar on a phone is opened and closed by the inline
// script of workshop/base.html: it runs while the page is parsed, so the menu
// button answers before the deferred scripts, this file among them, have
// loaded.
// Sidebar from md up: collapses to its icons. The state is a cookie, so the
// next page comes collapsed from the server without flicker. Collapsed, the
// labels show as tooltips to the right of the icons.
function sidebarLinks() {
    return document.querySelectorAll("#workshop-sidebar .nav-link");
}

document.addEventListener("click", function(event) {
    var button = event.target.closest("[data-sidebar-collapse]");
    if (!button) return;
    var sidebar = document.getElementById("workshop-sidebar");
    var collapsed = !sidebar.classList.contains("is-collapsed");
    sidebar.classList.toggle("is-collapsed", collapsed);
    button.setAttribute("aria-expanded", collapsed ? "false" : "true");
    document.cookie = "sidebar_collapsed=" + (collapsed ? "1" : "0") + "; path=/; max-age=31536000; samesite=lax";
    sidebarLinks().forEach(function(link) {
        var tooltip = bootstrap.Tooltip.getInstance(link);
        if (tooltip) tooltip.dispose();
    });
});

["mouseover", "focusin"].forEach(function(type) {
    document.addEventListener(type, function(event) {
        // After a swap the focus can land on the document itself.
        if (!(event.target instanceof Element)) return;
        var link = event.target.closest("#workshop-sidebar.is-collapsed .nav-link");
        if (!link || bootstrap.Tooltip.getInstance(link)) return;
        var label = link.querySelector(".nav-label");
        if (!label) return;
        bootstrap.Tooltip.getOrCreateInstance(link, {
            title: label.textContent.trim(),
            placement: "right",
            trigger: "hover focus",
        }).show();
    });
});

let expandAll = document.getElementById('expand-all');
if (expandAll) {
    document.getElementById('expand-all').onclick = function(){
        //click me function!
        console.log(this.getAttribute('aria-expanded'));
        this.setAttribute('aria-expanded', this.getAttribute('aria-expanded') !== 'true');
        this.classList.toggle('show');
        var addShow = false;
        if (this.classList.contains('show')) {
            addShow = true;
        }
        let children = document.querySelectorAll('.collapse');
        // console.log(children);
        children.forEach((c)=>{
            if (addShow) {
                c.classList.add('show');
                document.querySelector('[data-bs-target="#' + c.id + '"]').setAttribute('aria-expanded', true);
            } else {
                c.classList.remove('show');
                document.querySelector('[data-bs-target="#' + c.id + '"]').setAttribute('aria-expanded', false);
            }
        })
    }

}

$('header .shopping-basket a').click(function(e) {
    var modalEl = document.querySelector('.modal-checkout');
    var modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    modal.show();
})

function setTotalPrice(modal) {
    var totalBasketPrice = 0;
    modal.find('table tbody tr.product').each(function(){
        if ($(this).data('product-price')) {
            var quantity = parseInt(($(this).data('quantity')));
            totalBasketPrice += quantity * parseFloat($(this).data('product-price')).toFixed(2);
        }
    });
    if (totalBasketPrice > 0) {
        modal.find('.price').removeClass('d-none');
        modal.find('.price').addClass('table-row');
        modal.find('.price-total span').html(totalBasketPrice.toLocaleString(undefined, { maximumFractionDigits: 2, minimumFractionDigits: 2 }));
    } else {
        modal.find('.price').addClass('d-none');
        modal.find('.price').removeClass('table-row');
        modal.find('.price-total span').html();
    }
    console.log('TOTAL BASKET PRICE: ', totalBasketPrice);
}



function setTotalBasketQuantity(modal) {
    var basket = $('#basket');
    var totalBasketQuantity = 0;
    $('.product-card .product-quantity').each(function(){
        var quantity = parseInt($(this).val());
        totalBasketQuantity += quantity;
    });
    console.log('TOTAL BASKET QTY:', totalBasketQuantity);
    if (totalBasketQuantity === 1) {
        basket.find('.single').removeClass('d-none').show();
        basket.find('.plural').hide();
        basket.find('.empty').hide();
        basket.find('.current-order').hide();

    } else if (totalBasketQuantity > 1) {
        basket.find('.plural').removeClass('d-none').show();
        basket.find('.single').hide();
        basket.find('.empty').hide();
        basket.find('.plural .qty').html(totalBasketQuantity);
        basket.find('.current-order').hide();
    }
    if (totalBasketQuantity == 0) {
        // $('header .shopping-basket').hide();
        // $('header .shopping-basket .order-quantity').show().html(totalBasketQuantity);
        $('header .shopping-basket .order-quantity').hide();
        basket.find('.summary').hide();
        if (basket.hasClass('has-order')) {
            basket.find('.current-order').show();
        } else {
            basket.find('.empty').removeClass('d-none').show();
        }
        // modal.find('form .form-check.terms-conditions').removeClass('d-none').hide();
        // modal.find('form button[type="submit"]').removeClass('d-none').hide();
        // modal.find('form button[data-bs-dismiss="modal"]').show();
        // modal.find('.modal-title span').removeClass('d-none').hide();
        // modal.find('form input[type="reset"]').removeClass('d-none').hide();
    } else {
        basket.find('.summary').removeClass('d-none').show();
        basket.find('.empty').hide();
        if (totalBasketQuantity > 0) {
            $('header .shopping-basket .order-quantity').removeClass('d-none');
            $('header .shopping-basket .order-quantity').show().html(totalBasketQuantity);
        }
        // // modal.find("form").dirty("setAsDirty");
        // modal.find("form .form-check.terms-conditions").removeClass('d-none').show();
        // modal.find('form .form-check.terms-conditions input').attr("required", true);
        // modal.find('form button[type="submit"]').removeClass('d-none').show();
        // modal.find('form button[data-bs-dismiss="modal"]').hide();
        // modal.find('.modal-title span').removeClass('d-none').show();
        // modal.find('form input[type="reset"]').removeClass('d-none').show();
        // modal.find('.text-cancel').hide();
        // modal.find('.text-change').show();
    }
}

function updateModalChange(modal){
    var form = modal.find('form');
    console.log('changed');
    form.find('.form-check.terms-conditions').removeClass('d-none').show();
    form.find('input[type="reset"]').removeClass('d-none').show();
    form.find('button.btn-update').removeClass('d-none').show();
    form.find('button.btn-cancel').removeClass('d-none').hide();
    form.find('a[data-bs-dismiss="modal"]').hide();
    modal.find('.modal-title span').removeClass('d-none').show();
    form.find('table').show();
    form.find('.message-empty-checkout').addClass('d-none').hide();
}
function updateModalUnchange(modal){
    var form = modal.find('form');
    console.log('unchanged');
    form.find('.form-check.terms-conditions').removeClass('d-none').hide();
    form.find('button.btn-update').removeClass('d-none').hide();
    form.find('button.btn-cancel').removeClass('d-none').hide();
    form.find('input[type="reset"]').removeClass('d-none').hide();
    form.find('a[data-bs-dismiss="modal"]').show();
    modal.find('.modal-title span').removeClass('d-none').hide();
}
function updateModalStorno(modal) {
    console.log('storno');
    var form = modal.find('form');
    form.find('.form-check.terms-conditions').removeClass('d-none').hide();
    form.find('.form-check.terms-conditions input').attr("required", false);
    form.find('button.btn-update').removeClass('d-none').hide();
    form.find('button.btn-cancel').removeClass('d-none').show();
    form.find('a[data-bs-dismiss="modal"]').hide();
    form.find('table').hide();
    form.find('.message-empty-checkout').removeClass('d-none').show();
}
function updateModalEmpty(modal) {
    console.log('empty');
    var form = modal.find('form');
    form.find('.form-check.terms-conditions').removeClass('d-none').hide();
    // form.find('.form-check.terms-conditions input').attr("required", false);
    form.find('table').hide();
    form.find('.message-empty-checkout').removeClass('d-none').show();
    form.find('a[data-bs-dismiss="modal"]').removeClass('d-none').show();
    form.find('button.btn-update').removeClass('d-none').hide();
    form.find('button.btn-cancel').removeClass('d-none').hide();
}

function updateModal(modal, basketQuantity, totalQuantity) {
    var form = modal.find('form');
    console.log('updateModal', basketQuantity, totalQuantity);
    if (basketQuantity === 0) {
        updateModalUnchange(modal);
    } else {
        updateModalChange(modal);
    }
    if (totalQuantity ===0) {
        if (form.hasClass('has_order')) {
            updateModalStorno(modal);
        } else {
            updateModalEmpty(modal);
        }
    }
}

function updateProduct(modal, product, qty, maintainOrderedQty) {
    qty = parseInt(qty);
    console.log('Update product', product, qty, maintainOrderedQty);
    // basket.find('.summary').removeClass('d-none');
    // basket.find('.current-order').hide();
    var row = modal.find("tr[data-product='" + product + "']");
    var orderedQuantity = row.data('ordered-quantity');
    // set current product basket qty
    row.data('basket-quantity', Math.max(0, qty));
    if (maintainOrderedQty) {
        qty = orderedQuantity + qty;
    }
    row.data('quantity', qty);
    row.find('select.order-quantity').val(qty);
    console.log('qty', qty > 0);
    if (qty > 0) {
        row.css('display', '');
        row.removeClass('d-none');
        row.addClass('table-row');
        console.log('show row');
    }
    //  else if (qty == 0) {
    //     row.addClass('d-none');
    //     row.removeClass('table-row');
    // }
    var productPrice = row.data('product-price');
    if (productPrice) {
        productPrice = parseFloat(productPrice);
        productPrice = qty * productPrice;
        // productPrice = parseFloat((+productPrice).toFixed(2));
        if (productPrice > 0 ) {
            row.find('.sale-price').removeClass('d-none').find('.price').html(productPrice.toLocaleString(undefined, { maximumFractionDigits: 2, minimumFractionDigits: 2 }));
        } else {
            row.find('.sale-price').addClass('d-none');
        }
    }
    // basket.removeClass('d-none');
}

$(document).on('keyup', 'input.product-quantity', function() {
    var _this = $(this);
    var min = parseInt(_this.attr('min')) || 1; // if min attribute is not defined, 1 is default
    var max = parseInt(_this.attr('max')) || 100; // if max attribute is not defined, 100 is default
    var val = parseInt(_this.val()) || (min - 1); // if input char is not a number the value will be (min - 1) so first condition will be true
    if (val < min)
        val = min
    if (val > max)
        val = max
    _this.val(val);
    // var product = _this.data('product');
    // updateProduct(product, val, true);
    var modal = $('.modal-checkout');
    setTotalBasketQuantity(modal);
    // setTotalPrice(modal);
});

let plus_btns = document.querySelectorAll('.input-group .btn-plus');
let minus_btns = document.querySelectorAll('.input-group .btn-minus');
let qty_inputs = document.querySelectorAll('.input-group input[type=number]');
   plus_btns.forEach(btn=>{
    console.log(btn.disabled)
    if (!btn.previousElementSibling.disabled){
        btn.addEventListener('click', ()=>{
            var value = (btn.previousElementSibling.value == btn.previousElementSibling.max) ? btn.previousElementSibling.max : parseInt(btn.previousElementSibling.value) + 1;
            btn.previousElementSibling.value = value
            // var product = btn.getAttribute('data-product');
            // updateProduct(product, value, true);
            var modal = $('.modal-checkout');
            setTotalBasketQuantity(modal);
            // setTotalPrice(modal);
        })
    }
})
minus_btns.forEach(btn=>{
    if (!btn.nextElementSibling.disabled) {
        btn.addEventListener('click', ()=>{
            var value = (btn.nextElementSibling.value == 0) ? 0 : btn.nextElementSibling.value - 1;
            btn.nextElementSibling.value = value;
            // var product = btn.getAttribute('data-product');
            // updateProduct(product, value, true);
            var modal = $('.modal-checkout');
            setTotalBasketQuantity(modal);
            // setTotalPrice(modal);
            })
        }
    })

$('.modal-checkout .btn-delete, .modal-abo .btn-delete').click(function(){
    var tr = $(this).parents('tr');
    tr.hide();
    tr.find('.order-quantity').val(0).change();
})
$('.modal-checkout form, .modal-abo form').on('reset', function(e)
{
    console.log('reset');
    var form = $(this);
    setTimeout(function() {
        console.log(form.find('tbody tr.product select'));
        $(this).parents('.modal').find('.modal-title span').hide();
        form.find('tbody tr.product select').change();
        form.find('.form-check.terms-conditions').removeClass('d-none').hide();
        form.find('button[type="submit"]').removeClass('d-none').hide();
        form.find('input[type="reset"]').removeClass('d-none').hide();
        form.find('a[data-bs-dismiss="modal"]').show();
        form.dirty("setAsClean");
        form.find('table').show();
        form.find('.message-empty-checkout').addClass('d-none').hide();
        form.find('.message-abo-orders').addClass('d-none');
        updatePosHint(form.find('.pos-select'));
        // The dropdown over the select shows the value the reset brought back.
        form.find('.pos-select').trigger('pos-dropdown-update');

        // var basket = $('#basket');
        // $('header .shopping-basket .order-quantity').hide();
        // var modal = form.parents('.modal-checkout');
        // $('.product-card .product-quantity').val(0);
        // setTotalBasketQuantity(modal);
        // basket.find('.summary').hide();
        // basket.find('.empty').show();
        // basket.find('.current-order').show();
     });
});

// The pick-up location has to be chosen when the usual one isn't offered on
// that production day, the hint stays as a note once that is done.
function updatePosHint(select) {
    var missing = select.prop('required') && !select.val();
    select.toggleClass('border-danger', missing);
    select.closest('form').find('.pos-hint').toggleClass('text-danger', missing).toggleClass('text-muted', !missing);
}
$('.pos-select').on('invalid', function() {
    this.setCustomValidity($(this).data('required-message') || '');
}).on('change', function() {
    this.setCustomValidity('');
    updatePosHint($(this));
});

// A dropdown over the select of the pick-up locations whose options show the
// address and pick-up times of each one: in the sign-up and profile forms
// (PointOfSaleSelect in users/forms.py) and in the checkout (checkout.html).
// The select stays in the form and holds the value.
function initPosDropdown(select) {
    function content(option) {
        var fragment = $('<span class="pos-dropdown-option"></span>');
        fragment.append($('<span class="pos-dropdown-name"></span>').text(option.text()));
        ['address', 'pickupTimes'].forEach(function(key) {
            if (option.data(key)) {
                fragment.append($('<small class="d-block text-muted"></small>').text(option.data(key)));
            }
        });
        return fragment;
    }
    var inline = select.hasClass('d-inline');
    var toggle = $('<button type="button" class="form-select text-start pos-dropdown-toggle" data-bs-toggle="dropdown" aria-haspopup="listbox" aria-expanded="false"></button>');
    var menu = $('<ul class="dropdown-menu shadow" role="listbox"></ul>');
    select.find('option').each(function() {
        var option = $(this);
        // The placeholder of the checkout ("Please choose …") is no choice.
        if (option.prop('disabled') || option.val() === '') {
            return;
        }
        var item = $('<button type="button" class="dropdown-item" role="option"></button>').append(content(option));
        item.data('value', option.val()).on('click', function() {
            select.val(option.val()).trigger('change');
        });
        menu.append($('<li></li>').append(item));
    });
    function update() {
        // Closed it is one line with the name, as a select; the details are in
        // the options of the open dropdown.
        toggle.text(select.find('option:selected').text());
        toggle.prop('disabled', select.prop('disabled'));
        toggle.toggleClass('is-invalid', select.hasClass('is-invalid') || select.hasClass('border-danger'));
        menu.find('.dropdown-item').each(function() {
            var chosen = String($(this).data('value')) === String(select.val());
            $(this).toggleClass('active', chosen).attr('aria-selected', chosen ? 'true' : 'false');
        });
    }
    update();
    select.on('change pos-dropdown-update', update);
    // A hidden select can't show the browser's message for a missing choice:
    // the dropdown is marked and focused instead, the hint below says why.
    select.on('invalid', function(event) {
        event.preventDefault();
        toggle.addClass('is-invalid').trigger('focus');
    });
    toggle.attr('aria-labelledby', $('label[for="' + select.attr('id') + '"]').attr('id') || null);
    toggle.toggleClass('form-select-xs', select.hasClass('form-select-xs'));
    var dropdown = $('<div class="dropdown pos-dropdown"></div>').toggleClass('pos-dropdown-inline', inline);
    select.addClass('d-none').removeClass('d-inline').after(dropdown.append(toggle, menu));
}
$(function() {
    $('select[data-pos-dropdown]').each(function() {
        initPosDropdown($(this));
    });
});

var aboProductDays = {};
$(function(){
    $('.link-new-tab a').attr('target', '_blank');
    $('.link-new-tab a').attr('rel', 'nofollow noopener');
    $('.modal-checkout, .modal-abo').on('hide.bs.modal', function() {
        // // console.log('hide', $('.modal-checkout form input[type="reset"]'));
        $(this).find('form input[type="reset"]').click();
    })
    $('.modal-checkout').on('show.bs.modal', function() {
        var modal = $(this);
        if ($(this).hasClass('in-checkout')) {
            var basketQuantity = 0;
            var totalBasketQuantity = 0;
            $('.product-card').each(function(){
                var product = $(this).data('product');
                var orderedQty = $(this).data('ordered-quantity');
                var quantity = parseInt($(this).find('.product-quantity').val()) || 0;
                totalBasketQuantity = totalBasketQuantity + orderedQty + quantity;
                basketQuantity += basketQuantity + quantity;
                console.log(product, quantity);
                updateProduct(modal, product, quantity, true);
                // totalBasketQuantity += quantity;
            });
            setTotalPrice(modal);
            console.log('basketQuantity', basketQuantity);
            console.log('totalBasketQuantity', totalBasketQuantity);
            updateModal(modal, basketQuantity, totalBasketQuantity);
        }
        var productionDay = modal.data('production-day');
        // TODO should not be a fix url
        $.get('/shop/api/production-day-abo-products/' + productionDay + '/' ,function(data, status){
            aboProductDays = data;
        });
    })
    if ($('.modal-checkout.in-checkout').length) {
        console.log('checkout exists');
        $('header .shopping-basket').addClass('d-lg-block');
    }
    // } else {
    //     console.log('checkout not');
    //     $('header .shopping-basket').removeClass('d-lg-block');
    // }
    var initdata = $('.modal-checkout form').serialize();

    $('.modal-checkout form select').change(function(){
        // console.log('form select change');
        // var basketQty = this.value;
        // // set number input of product card
        // var orderedQty = $(this).parents('tr').data('ordered-quantity');
        // if (orderedQty) {
        //     console.log('detect qty select change to set total basket qty');
        //     var qty = Math.max(basketQty - orderedQty, 0);
        //     $(this).parents('tr').data('basket-quantity', qty);
        //     var basket = $('#basket');
        //     var modal = $(this).parents('.modal-checkout');
        //     setTotalBasketQuantity(modal, basket);
        //     // $('input[data-product=' + $(this).parents('tr').data('product') + ']').val(qty);
        // } else {
        //     $('input[data-product=' + $(this).parents('tr').data('product') + ']').val(basketQty);
        // }
    })
    $('.modal-abo form select.order-quantity').change(function(){
        // quantity changes in the abo modal
        console.log('detect abo modal form change');
        var form = $(this).parents('form');
        var modal = $(this).parents('.modal');
        var product = $(this).parents('tr').data('product');
        console.log($(this).val());
        var qty = this.value;
        updateProduct(modal, product, qty, false);
        var basketQuantity = 0;
        form.find('tr.product select').each(function(){
            var qty = parseInt($(this).val());
            basketQuantity = basketQuantity + qty;
        })
        if (basketQuantity === 0) {
            updateModalStorno(modal);
        } else if (form.dirty('isDirty')) {
            updateModalChange(modal);
        } else {
            updateModalUnchange(modal);
        }
    })
    $('.modal-checkout form tr.product .abo-checkbox, .modal-checkout form tr.product select.order-quantity').change(function(){
        // show info message about created abo orders
        var form = $(this).parents('form');
        var currentAboProductDays = [];
        console.log("aboProductDays", aboProductDays);
        form.find('tr.product .abo-checkbox:checked').each(function(){
            var product = $(this).attr('name').replace('productabo-', '');
            var selectedQty = parseInt($(this).parents('tr.product').find('select.order-quantity').val());
            if (aboProductDays[product]) {
                for (const [key, value] of Object.entries(aboProductDays[product])) {
                    // console.log(value - selectedQty);
                    if (value - selectedQty >= 0){
                        currentAboProductDays.push(key)
                    }
                  }
            }
        })
        // console.log(aboProductDays);
        // console.log(currentAboProductDays);
        // currentAboProductDays = Object.keys(currentAboProductDays).filter((key) => currentAboProductDays[key] > 0)
        if (currentAboProductDays.length) {
            currentAboProductDays = Array.from(new Set(currentAboProductDays));
            currentAboProductDays.sort((a, b) => a - b);
            // console.log(currentAboProductDays);
            currentAboProductDays = currentAboProductDays.map((str) => {
                return new Date(str).toLocaleDateString('de-DE');
            });
            $('.alert.message-abo-orders').removeClass('d-none').find('span').html(currentAboProductDays.join(', '));
        } else {
            $('.alert.message-abo-orders').addClass('d-none');
        }

    });
    $('.modal-checkout form input, .modal-checkout form select.order-quantity, .modal-checkout form select.pos-select').change(function() {
        // Any changes in the checkout or order modal
        console.log('detect checkout/order modal form change');
        var form = $(this).parents('form');
        var modal = $(this).parents('.modal-checkout');
        var nowdata = form.serialize();
        // console.log(form, form.dirty('isClean'), form.dirty('isDirty'), form.dirty('showDirtyFields'));
        if ($(this).hasClass('order-quantity')) {
            var product = $(this).parents('tr').data('product');
            var qty = this.value;
            var modal = $(this).parents('.modal-checkout');
            if (modal.hasClass('in-checkout')) {
                // only maintain ordered qty if we are in a real checkout and not just updating an order
                var orderedQty = $(this).parents('tr').data('ordered-quantity');
                if (orderedQty) {
                    qty = qty - orderedQty;
                }
                updateProduct(modal, product, qty, true);
            } else {
                updateProduct(modal, product, qty, false);
            }
            setTotalPrice(modal);
        }
        var basketQuantity = 0;
        var totalBasketQuantity = 0;
        form.find('tr.product select').each(function(){
            var orderedQty = $(this).parents('tr').data('ordered-quantity');
            var qty = parseInt($(this).val());
            totalBasketQuantity = totalBasketQuantity + qty;
            basketQuantity = basketQuantity + (orderedQty - qty);
        })
        if (totalBasketQuantity === 0) {
            if (form.hasClass('has_order')) {
                updateModalStorno(modal);
            } else {
                updateModalEmpty(modal);
            }
        } else if (basketQuantity > 0 ){
            updateModalChange(modal);
        } else if (form.dirty('isDirty')) {
            updateModalChange(modal);
        } else {
            updateModalUnchange(modal);
        }
    });
    $('.product-card .figure.has-video img').click(function(){
        var figure = $(this).parents('.figure');
        var play_button = $(figure).find('.fa-circle-play');
        var video = $(figure).find('.video-container');
        var mute_btn = $(figure).find('.btn-mute');

        if (video.length) {
            mute_btn.show();
            $(figure).find('.product-tags').hide();
            video.css('height',figure.outerHeight() + "px");
            video.show();
            var video_element = video.find('video').get(0);
            video_element.play();
            $(figure).find('img').hide();
            video_element.addEventListener('play', function() {
                $(this).find('.fa-circle-play').hide();
            });

            // Event listener for 'pause' to show the button
            video_element.addEventListener('pause', function() {
                play_button.show();
            });
            // Event listener for 'ended' to show the button
            video_element.addEventListener('ended', function() {
                play_button.show();
                $(figure).find('img').show();
                $(figure).find('.product-tags').show();
                video.hide();
            });

            // Initial icon setup to play or pause
            video_element.addEventListener('playing', () => {
                play_button.hide();
            });
            $(video_element).add(play_button).click(function() {
                if (video_element.paused) {
                    video_element.play();
                    play_button.hide();
                } else {
                    video_element.pause();
                    play_button.show();
                }
            });
            $(figure).find('.btn-mute').click(function() {
                video_element.muted = !video_element.muted;
                if (video_element.muted) {
                    mute_btn.find('.fa-volume-xmark').show();
                    mute_btn.find('.fa-volume-high').hide();
                } else {
                    mute_btn.find('.fa-volume-xmark').hide();
                    mute_btn.find('.fa-volume-high').show();
                }
            })
        }
    });
});



var navbar = document.getElementById('navbar');
if(navbar && !navbar.classList.contains('nav-bg-dark')) {
    window.onscroll = function () {
        if (document.body.scrollTop >= 200 || document.documentElement.scrollTop >= 200 ) {
            navbar.classList.add("nav-bg-dark");
        }
        else {
            navbar.classList.remove("nav-bg-dark");
        }
    };
}
const myCollapsible = document.getElementById('navbarSupportedContent')
const header = document.querySelector('header');
if (myCollapsible) {
    myCollapsible.addEventListener('show.bs.collapse', event => {
        navbar.classList.add("nav-bg-dark");
        header.classList.add("open");
        document.body.classList.add("position-fixed-mobile");
    })
    myCollapsible.addEventListener('hidden.bs.collapse', event => {
        header.classList.remove("open");
        document.body.classList.remove("position-fixed-mobile");
        if (document.body.scrollTop >= 200 || document.documentElement.scrollTop >= 200 ) {
        } else {
            navbar.classList.remove("nav-bg-dark");
        }

    })
}
$(function() {
    // open external links and documents in a new tab
    $('a[href^="http"], a[href^="/documents/"]').attr({'target': '_blank', 'rel': 'nofollow noopener'});
    $('a[href^="/documents/"]').attr({'target': '_blank'});

    $('#id_message').change(function(){
        this.closest('form').submit();
    });
    var offset = 77;
    if ($('#basket').length) {
        var boxInitialTop = $('#basket').offset().top;
        // var width = $('.sticky').width();
        // console.log('width: ', width);
        $(window).scroll(function () {
          if ($(window).scrollTop() > boxInitialTop - offset) {
            $('header .shopping-basket').removeClass('invisible');
            // $('.sticky').addClass('sticked').css({position: 'fixed', top: offset + 'px', width: width + 'px'})
        } else {
              $('header .shopping-basket').addClass('invisible');
            // $('.sticky').removeClass('sticked').css({position: 'static', width: 'auto'});
          }
        });
    }
});

var openRecipeCollapses = [];
var amountSaved = {};
var amountSent = {};
var amountInflight = {};

function amountInput(form) {
    return form.querySelector("input[name=amount]");
}

function refreshAmountForms() {
    document.querySelectorAll(".amount-form").forEach(function(form) {
        var input = amountInput(form);
        if (!(input.id in amountSaved)) amountSaved[input.id] = input.value;
        var busy = amountInflight[form.id] > 0;
        input.classList.toggle("border-warning", input.value !== amountSaved[input.id]);
        form.querySelector(".amount-unit").classList.toggle("d-none", busy);
        form.querySelector(".amount-spinner").classList.toggle("d-none", !busy);
    });
}

function amountFormsDirty() {
    return [].some.call(document.querySelectorAll(".amount-form"), function(form) {
        return amountInflight[form.id] > 0 || amountInput(form).value !== amountSaved[amountInput(form).id];
    });
}

document.addEventListener("DOMContentLoaded", refreshAmountForms);
document.addEventListener("input", function(event) {
    if (event.target.closest(".amount-form")) refreshAmountForms();
});
document.addEventListener("htmx:config:request", function(event) {
    var form = event.target.closest(".amount-form");
    if (!form) return;
    var input = amountInput(form);
    var sourceEvent = event.detail.ctx.sourceEvent;
    var trigger = sourceEvent ? sourceEvent.type : "";
    var unchanged = input.value === amountSaved[input.id] || (amountInflight[form.id] > 0 && input.value === amountSent[form.id]);
    if (!input.checkValidity()) {
        if (trigger !== "input") input.reportValidity();
        event.preventDefault();
        return;
    }
    if (unchanged && trigger !== "submit") event.preventDefault();
});
document.addEventListener("htmx:before:request", function(event) {
    var form = event.target.closest(".amount-form");
    if (!form) return;
    var input = amountInput(form);
    event.detail.ctx.amountCounted = true;
    amountSent[form.id] = input.value;
    amountInflight[form.id] = (amountInflight[form.id] || 0) + 1;
    refreshAmountForms();
});
document.addEventListener("htmx:finally:request", function(event) {
    // A request that swapped its own element out ends on the document.
    if (!(event.target instanceof Element)) return;
    var form = event.target.closest(".amount-form");
    if (!form || !event.detail.ctx.amountCounted) return;
    amountInflight[form.id] -= 1;
    refreshAmountForms();
});
function isRecipeSwap(event) {
    // A swap that replaced its own target ends on the document.
    return event.target instanceof Element && event.target.closest("#recipe-figures");
}

document.addEventListener("htmx:before:swap", function(event) {
    if (!isRecipeSwap(event)) return;
    openRecipeCollapses = [].map.call(document.querySelectorAll("#recipe-figures .collapse.show"), function(el) {
        return el.id;
    });
});
document.addEventListener("htmx:after:swap", function(event) {
    if (!isRecipeSwap(event)) return;
    openRecipeCollapses.forEach(function(id) {
        var el = document.getElementById(id);
        if (el) el.classList.add("show");
    });
    showMessages();
    var failed = document.querySelector("#messages .toast");
    if (event.target.id === "add-ingredient-form" && !failed) resetAddIngredient();
    var form = event.target.closest(".amount-form");
    document.querySelectorAll(".amount-form input[name=amount]").forEach(function(other) {
        if (other !== document.activeElement && (!form || other !== amountInput(form))) {
            amountSaved[other.id] = other.value;
        }
    });
    if (!form) {
        refreshAmountForms();
        return;
    }
    var input = amountInput(form);
    if (!failed) amountSaved[input.id] = amountSent[form.id];
    refreshAmountForms();
    if (!failed && input.value === amountSaved[input.id]) {
        input.classList.add("is-valid");
        setTimeout(function() { input.classList.remove("is-valid"); }, 1500);
    }
});
document.addEventListener("keydown", function(event) {
    if (event.key !== "Tab" || !event.target.closest(".amount-form")) return;
    var inputs = [].filter.call(document.querySelectorAll(".amount-form input[name=amount], #add-ingredient-weight"), function(input) {
        return input.offsetParent !== null && !input.disabled;
    });
    var next = inputs[inputs.indexOf(event.target) + (event.shiftKey ? -1 : 1)];
    if (!next) return;
    event.preventDefault();
    next.focus();
    next.select();
});
$(document).on("select2:open", function() {
    setTimeout(function() {
        var search = document.querySelector(".select2-container--open .select2-search__field");
        if (search) search.focus();
    }, 0);
});

var addIngredientForm = document.getElementById("add-ingredient-form");

function addIngredientSelect() {
    return $("#id_ingredient");
}

function toggleNewIngredient(isNew) {
    addIngredientForm.querySelector(".add-ingredient-new").classList.toggle("d-none", !isNew);
}

function resetAddIngredient() {
    addIngredientForm.reset();
    addIngredientSelect().val(null).trigger("change");
    toggleNewIngredient(false);
    document.getElementById("add-ingredient-weight").focus();
}

if (addIngredientForm) {
    var addIngredientWeight = document.getElementById("add-ingredient-weight");
    $(document).on("select2:select", "#id_ingredient", function(event) {
        var isNew = String(event.params.data.id).indexOf("new:") === 0;
        toggleNewIngredient(isNew);
        if (isNew) {
            addIngredientForm.querySelector("select[name=category]").focus();
        } else if (addIngredientWeight.value && addIngredientWeight.checkValidity()) {
            addIngredientForm.requestSubmit();
        } else {
            addIngredientWeight.focus();
        }
    });
    $(document).on("select2:clear select2:unselect", "#id_ingredient", function() {
        toggleNewIngredient(false);
    });
    addIngredientWeight.addEventListener("keydown", function(event) {
        if (event.key !== "Tab" || event.shiftKey) return;
        event.preventDefault();
        addIngredientSelect().select2("open");
    });
}
document.addEventListener("htmx:config:request", function(event) {
    if (event.target.id !== "add-ingredient-form") return;
    var weight = document.getElementById("add-ingredient-weight");
    if (!weight.value || !weight.checkValidity()) {
        weight.reportValidity();
        event.preventDefault();
    } else if (!addIngredientSelect().val()) {
        event.preventDefault();
        addIngredientSelect().select2("open");
    }
});
var recipeFigures = document.getElementById("recipe-figures");

function closePercentRow(row) {
    if (row) row.classList.remove("row-percent");
}

function initRecipePopovers() {
    document.querySelectorAll('#recipe-figures [data-bs-toggle="popover"]').forEach(function(el) {
        var popover = bootstrap.Popover.getInstance(el);
        if (popover && el.getAttribute("title")) {
            popover.dispose();
            popover = null;
        }
        if (!popover) new bootstrap.Popover(el);
    });
}

if (recipeFigures) {
    document.addEventListener("click", function(event) {
        var button = event.target.closest(".percent-edit");
        if (!button) return;
        var input = document.getElementById("percent-" + button.dataset.row);
        if (!input || input.disabled) return;
        if (!document.getElementById("recipe-figures").classList.contains("unit-percent")) {
            document.getElementById("row-" + button.dataset.row).classList.add("row-percent");
        }
        input.focus();
        input.select();
    });
    document.addEventListener("focusout", function(event) {
        if (!event.target.closest(".row-percent form.unit-percent-only")) return;
        closePercentRow(event.target.closest(".row-percent"));
    });
    document.addEventListener("keydown", function(event) {
        if (event.key !== "Escape") return;
        var row = event.target.closest(".row-percent");
        if (!row) return;
        event.target.value = amountSaved[event.target.id];
        refreshAmountForms();
        closePercentRow(row);
    });
    document.addEventListener("htmx:before:swap", function(event) {
        if (!isRecipeSwap(event)) return;
        document.querySelectorAll('#recipe-figures [data-bs-toggle="popover"]').forEach(function(el) {
            var popover = bootstrap.Popover.getInstance(el);
            if (popover) popover.hide();
        });
    });
    document.addEventListener("htmx:after:swap", function(event) {
        if (isRecipeSwap(event)) initRecipePopovers();
    });
}
var ingredientOrder = [];

function rootRowIds() {
    return [].map.call(document.querySelectorAll('#recipe-figures li[id^="row-"]'), function(row) {
        return row.id;
    });
}

document.addEventListener("htmx:before:swap", function(event) {
    if (event.target.id === "sort-ingredients") ingredientOrder = rootRowIds();
});
document.addEventListener("htmx:after:swap", function(event) {
    if (event.target.id !== "sort-ingredients") return;
    rootRowIds().forEach(function(id, index) {
        if (ingredientOrder[index] === id) return;
        var row = document.getElementById(id);
        row.classList.add("bg-warning", "bg-opacity-25");
        setTimeout(function() { row.classList.remove("bg-warning", "bg-opacity-25"); }, 1200);
    });
});

document.addEventListener("keydown", function(event) {
    if (!event.target.matches(".instructions-input, .note-input")) return;
    var form = event.target.closest("form");
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        form.requestSubmit();
    } else if (event.key === "Escape") {
        var cancel = form.querySelector(".instructions-cancel, .note-cancel");
        if (!cancel) return;
        event.preventDefault();
        cancel.click();
    }
});

// Buttons with data-confirm-tap need a second tap within three seconds, a
// first tap only arms them. Works for touch screens where a confirm dialog
// is in the way.
var armedTap = null;
var armedTapTimeout = null;

function disarmTap() {
    if (!armedTap) return;
    armedTap.classList.remove("is-armed");
    armedTap = null;
    clearTimeout(armedTapTimeout);
}

document.addEventListener("click", function(event) {
    var button = event.target.closest("[data-confirm-tap]");
    if (button === armedTap && button) {
        disarmTap();
        return;
    }
    disarmTap();
    if (!button) return;
    event.preventDefault();
    armedTap = button;
    button.classList.add("is-armed");
    armedTapTimeout = setTimeout(disarmTap, 3000);
});

var armedDelete = null;
var armedDeleteTimeout = null;

function disarmDelete() {
    if (!armedDelete) return;
    armedDelete.classList.replace("btn-danger", "btn-outline-primary");
    armedDelete.querySelector(".delete-label").classList.remove("d-sm-inline");
    armedDelete = null;
    clearTimeout(armedDeleteTimeout);
}

document.addEventListener("click", function(event) {
    var link = event.target.closest(".delete-link");
    if (link !== armedDelete) disarmDelete();
    if (!link || !window.htmx) return;
    event.preventDefault();
    if (!armedDelete) {
        armedDelete = link;
        link.classList.replace("btn-outline-primary", "btn-danger");
        link.querySelector(".delete-label").classList.add("d-sm-inline");
        armedDeleteTimeout = setTimeout(disarmDelete, 3000);
        return;
    }
    disarmDelete();
    var row = link.closest(".list-group-item");
    row.style.transition = "opacity 200ms";
    row.style.opacity = "0.3";
    htmx.ajax("POST", link.getAttribute("href"), {
        source: "#recipe-figures",
        target: "#recipe-figures",
        select: "#recipe-figures",
        selectOOB: "#messages",
        swap: "outerMorph",
        headers: {"X-CSRFToken": link.dataset.csrf},
    });
});
document.addEventListener("keydown", function(event) {
    if (event.key === "Escape") disarmDelete();
});
window.addEventListener("beforeunload", function(event) {
    if (amountFormsDirty()) {
        event.preventDefault();
        event.returnValue = "";
    }
});

// Production plan: cards start collapsed, remember which ones were opened,
// per browser.
var expandedCardsKey = "production-plan-expanded";

function getExpandedCards() {
    try {
        return JSON.parse(localStorage.getItem(expandedCardsKey)) || [];
    } catch (error) {
        return [];
    }
}

function setExpandedCards(ids) {
    try {
        localStorage.setItem(expandedCardsKey, JSON.stringify(ids.slice(-200)));
    } catch (error) {}
}

function restoreExpandedCards() {
    getExpandedCards().forEach(function(id) {
        var body = document.getElementById(id);
        if (!body || !body.closest(".production-card")) return;
        body.classList.add("show");
        var toggle = document.querySelector('[data-bs-target="#' + id + '"]');
        if (toggle) toggle.setAttribute("aria-expanded", "true");
    });
}

document.addEventListener("DOMContentLoaded", restoreExpandedCards);
document.addEventListener("htmx:after:swap", restoreExpandedCards);

// A link to a card, e.g. the plan button on the production day, opens it and
// remembers it as open, so it stays open after the next swap.
function openLinkedCard(id) {
    if (typeof id !== "string") id = location.hash.slice(1);
    var card = id && document.getElementById(id);
    if (!card || !card.classList.contains("production-card")) return;
    var body = document.getElementById(id + "-body");
    if (body && body.classList.contains("collapse")) {
        body.classList.add("show");
        var toggle = document.querySelector('[data-bs-target="#' + body.id + '"]');
        if (toggle) toggle.setAttribute("aria-expanded", "true");
        var ids = getExpandedCards().filter(function(other) { return other !== body.id; });
        ids.push(body.id);
        setExpandedCards(ids);
    }
    card.scrollIntoView({ block: "start" });
}

document.addEventListener("DOMContentLoaded", openLinkedCard);
window.addEventListener("hashchange", openLinkedCard);

// The server renders every card collapsed, a morph would close an open card
// until htmx:after:swap opens it again. htmx swaps asynchronously, so the
// browser may paint in between: the card flickers and the page jumps.
document.addEventListener("DOMContentLoaded", function() {
    if (!window.htmx) return;
    htmx.registerExtension("production-card-open", {
        htmx_before_morph_attr: function(el, detail) {
            if (detail.attrName === "class" && el.classList.contains("show") &&
                el.parentElement && el.parentElement.classList.contains("production-card") &&
                !/(^|\s)show(\s|$)/.test(detail.newValue)) {
                return false;
            }
            if (detail.attrName === "aria-expanded" && el.matches(".production-card-title") &&
                el.getAttribute("aria-expanded") === "true") {
                return false;
            }
        }
    });
});

// Production plan: the dough a baker chose to make next, per card and browser.
// A cookie, so the server marks the current dough, see get_chosen_steps.
var chosenStepsCookie = "production_steps";

function setChosenStep(card, step) {
    var steps = {};
    var match = document.cookie.match(new RegExp("(?:^|; )" + chosenStepsCookie + "=([^;]*)"));
    try {
        if (match) steps = JSON.parse(decodeURIComponent(match[1]));
    } catch (error) {}
    steps[card] = step;
    // Numeric keys are in ascending order, the oldest plans go first.
    Object.keys(steps).slice(0, -50).forEach(function(key) { delete steps[key]; });
    document.cookie = chosenStepsCookie + "=" + encodeURIComponent(JSON.stringify(steps)) +
        "; path=/; max-age=2592000; SameSite=Lax";
}

document.addEventListener("htmx:config:request", function(event) {
    var button = event.target.closest && event.target.closest(".production-step-choose");
    if (button) setChosenStep(button.dataset.card, Number(button.dataset.step));
});

// Production plan: keep the card of a start, finish or cancel at its place
// on the screen. Content above it changes height with the swap, Safari doesn't
// anchor the scroll position like Chrome and Firefox do.
var swappedCard = null;

document.addEventListener("htmx:before:swap", function(event) {
    var card = event.target.closest && event.target.closest(".production-card");
    swappedCard = card ? {id: card.id, top: card.getBoundingClientRect().top} : null;
});
document.addEventListener("htmx:after:swap", function() {
    if (!swappedCard) return;
    var card = document.getElementById(swappedCard.id);
    if (card) window.scrollBy(0, card.getBoundingClientRect().top - swappedCard.top);
    swappedCard = null;
});
document.addEventListener("shown.bs.collapse", function(event) {
    var card = event.target.closest(".production-card");
    if (!card) return;
    var ids = getExpandedCards().filter(function(id) { return id !== event.target.id; });
    ids.push(event.target.id);
    setExpandedCards(ids);
    // A card the baker opened comes into view, if it doesn't fit already.
    var rect = card.getBoundingClientRect();
    if (rect.top < 0 || rect.bottom > window.innerHeight) {
        card.scrollIntoView({behavior: "smooth", block: "start"});
    }
});
document.addEventListener("hidden.bs.collapse", function(event) {
    if (!event.target.closest(".production-card")) return;
    setExpandedCards(getExpandedCards().filter(function(id) { return id !== event.target.id; }));
});

// Production plan: keep the screen of a tablet on while baking, with the
// Screen Wake Lock API (Safari on iPad from iPadOS 16.4).
var wakeLockKey = "production-plan-wake-lock";
var wakeLock = null;

function wakeLockWanted() {
    try {
        return localStorage.getItem(wakeLockKey) === "1";
    } catch (error) {
        return false;
    }
}

function renderWakeLockButton() {
    var button = document.getElementById("wake-lock-toggle");
    if (!button) return;
    if (!("wakeLock" in navigator)) return;
    button.classList.remove("d-none");
    button.classList.toggle("active", wakeLock !== null);
    button.setAttribute("aria-pressed", wakeLock !== null ? "true" : "false");
}

function requestWakeLock() {
    var toggle = document.getElementById("wake-lock-toggle");
    // On the day page only while the plan is the open pane.
    if (!("wakeLock" in navigator) || wakeLock || !toggle || toggle.closest(".tab-pane:not(.active)")) {
        renderWakeLockButton();
        return;
    }
    navigator.wakeLock.request("screen").then(function(lock) {
        wakeLock = lock;
        lock.addEventListener("release", function() {
            wakeLock = null;
            renderWakeLockButton();
        });
        renderWakeLockButton();
    }).catch(function() {
        renderWakeLockButton();
    });
}

document.addEventListener("click", function(event) {
    var toggle = event.target.closest("#wake-lock-toggle");
    if (!toggle) return;
    toggle.blur();
    // Safari may refuse the lock without a tap, so a tap on an inactive
    // button always turns it on.
    var wanted = wakeLock === null;
    try {
        localStorage.setItem(wakeLockKey, wanted ? "1" : "0");
    } catch (error) {}
    if (wanted) {
        requestWakeLock();
    } else if (wakeLock) {
        wakeLock.release();
    }
});

function resumeWakeLock() {
    if (wakeLockWanted() && document.visibilityState === "visible") {
        requestWakeLock();
    } else {
        renderWakeLockButton();
    }
}

document.addEventListener("DOMContentLoaded", resumeWakeLock);
document.addEventListener("htmx:after:swap", resumeWakeLock);
document.addEventListener("shown.bs.tab", function(event) {
    if (!event.target.closest(".day-tabs")) return;
    if (event.target.id === "plan-tab") {
        resumeWakeLock();
    } else if (wakeLock) {
        wakeLock.release();
    }
});
// The lock is released when the tab is hidden, take it again on return.
document.addEventListener("visibilitychange", resumeWakeLock);

// Production plan: a finished dough is collapsed. Keep one open that the baker
// opened again, the next swap or sync would close it otherwise.
var openedDoneSteps = new Set();

document.addEventListener("toggle", function(event) {
    if (!event.target.matches || !event.target.matches(".production-step-collapsed")) return;
    var id = event.target.closest(".production-step").id;
    if (event.target.open) {
        openedDoneSteps.add(id);
    } else {
        openedDoneSteps.delete(id);
    }
}, true);

// Production plan: htmx swaps the cards, so their popovers are made on the
// first hover or focus. They go before a swap, an open one would stay behind.
["mouseover", "focusin"].forEach(function(type) {
    document.addEventListener(type, function(event) {
        // After a swap the focus can land on the document itself.
        if (!(event.target instanceof Element)) return;
        var el = event.target.closest('.production-card [data-bs-toggle="popover"]');
        if (!el || bootstrap.Popover.getInstance(el)) return;
        bootstrap.Popover.getOrCreateInstance(el).show();
    });
});
document.addEventListener("htmx:before:swap", function() {
    document.querySelectorAll('.production-card [data-bs-toggle="popover"]').forEach(function(el) {
        var popover = bootstrap.Popover.getInstance(el);
        if (popover) popover.dispose();
    });
});

document.addEventListener("htmx:after:swap", function() {
    openedDoneSteps.forEach(function(id) {
        var details = document.querySelector("#" + id + " > .production-step-collapsed");
        if (details) details.open = true;
    });
});

// Production day: overview, orders, plan and pickup emails are panes of one
// page, the tab row switches them without loading. The open pane is kept in
// the URL hash, so a reload, a link to "#orders" or switching the day with
// htmx shows the same pane. The views of the plan are hashes of its pane too
// (data-pane-views), "#doughs" opens the plan with its doughs. Another hash,
// e.g. a card of the plan or the editor of an email, leaves the pane open
// that the page came with: the URLs of the plan and the pickup emails open
// the day page with theirs.
function dayPaneOf(hash) {
    if (!/^[\w-]+$/.test(hash)) return null;
    if (document.querySelector('.day-tabs [data-bs-target="#' + hash + '"]')) return hash;
    var owner = document.querySelector('.tab-pane[data-pane-views~="' + hash + '"]');
    return owner ? owner.id : null;
}
function showDayTab(id) {
    var button = document.querySelector('.day-tabs [data-bs-target="#' + id + '"]');
    if (button) bootstrap.Tab.getOrCreateInstance(button).show();
}
// The hash of a pane: the plan's is the view on screen.
function dayHash(id) {
    var pane = document.getElementById(id);
    var views = pane && pane.dataset.paneViews ? pane.dataset.paneViews.split(" ") : [];
    return views.indexOf(currentView) !== -1 ? currentView : id;
}
// Once a pane is chosen the address is the one of the day page, the URLs of
// the plan and the pickup emails were only the way in.
function setDayHash(id) {
    var tabs = document.querySelector(".day-tabs[data-day-url]");
    var url = (tabs ? tabs.dataset.dayUrl : location.pathname + location.search) + "#" + dayHash(id);
    if (location.pathname + location.search + location.hash !== url) {
        history.replaceState(history.state, "", url);
    }
}
// On a phone the tab row scrolls sideways, the open tab is moved into view.
// Only the row scrolls, not the page: scrollIntoView would also scroll up
// to the row after a swap further down, e.g. ticking a delivery bill.
function scrollDayTabIntoView() {
    var tab = document.querySelector(".day-tabs .nav-link.active");
    if (!tab) return;
    var row = tab.closest(".day-tabs").getBoundingClientRect();
    var rect = tab.getBoundingClientRect();
    if (rect.left < row.left) {
        tab.closest(".day-tabs").scrollLeft -= row.left - rect.left;
    } else if (rect.right > row.right) {
        tab.closest(".day-tabs").scrollLeft += rect.right - row.right;
    }
}

var dayTab = null;
// The view of the plan on screen, kept over a new fetch of the plan or
// switching the day. Any other hash shows the first view.
var currentView = location.hash.slice(1);

document.addEventListener("shown.bs.tab", function(event) {
    if (!event.target.closest(".day-tabs")) return;
    dayTab = event.target.getAttribute("data-bs-target").slice(1);
    setDayHash(dayTab);
    scrollDayTabIntoView();
});
document.addEventListener("DOMContentLoaded", function() {
    dayTab = dayPaneOf(location.hash.slice(1));
    if (dayTab) {
        showDayTab(dayTab);
    } else {
        var active = document.querySelector(".day-tabs .nav-link.active");
        if (active) dayTab = active.getAttribute("data-bs-target").slice(1);
    }
    scrollDayTabIntoView();
});
// The pickup emails come with the page so the editor of their text is
// started by its scripts. Should it not have started, e.g. after switching
// the day with htmx, their tab loads their page instead.
document.addEventListener("show.bs.tab", function(event) {
    if (event.target.id !== "reminder-tab") return;
    var input = document.querySelector("#reminder [data-draftail-input]");
    if (!input || input.parentNode.querySelector("[data-draftail-editor-wrapper]")) return;
    event.preventDefault();
    location.href = event.target.dataset.url;
});
// A new day page (switching the day) or a morphed one (start all) comes with
// the pane of the server, the one that was open opens again.
function keepDayTab() {
    var button = dayTab && document.getElementById(dayTab + "-tab");
    if (button && !button.classList.contains("active")) showDayTab(dayTab);
}
document.addEventListener("htmx:after:swap", keepDayTab);
document.addEventListener("htmx:after:swap", scrollDayTabIntoView);
// htmx pushes the URL of the new day without the hash.
document.addEventListener("htmx:after:history:push", function() {
    keepDayTab();
    if (dayTab && document.getElementById(dayTab + "-tab")) setDayHash(dayTab);
});
window.addEventListener("hashchange", function() {
    var pane = dayPaneOf(location.hash.slice(1));
    if (!pane) return;
    dayTab = pane;
    showDayTab(pane);
});
// The plan button of a product on the overview opens its card in the plan
// pane once the plan is there, until then it loads the plan's page.
document.addEventListener("click", function(event) {
    var link = event.target.closest(".day-product-plan");
    var id = link && link.hash.slice(1);
    if (!id || !document.getElementById(id)) return;
    event.preventDefault();
    currentView = "plan";
    showView(currentView);
    showDayTab("plan");
    openLinkedCard(id);
});
// The actions of the head that take a next come back to the open pane.
document.addEventListener("click", function(event) {
    var link = event.target.closest("#day-actions a[href*='next=']");
    if (!link || !dayTab) return;
    var url = new URL(link.href);
    var next = url.searchParams.get("next");
    if (!next || next.indexOf("#") !== -1) return;
    url.searchParams.set("next", next + "#" + dayHash(dayTab));
    link.href = url.toString();
});

// View switch: a pane shows one of its views at a time, e.g. the plan or its
// ingredients. The buttons of [data-view-switch] name the views, the parts of
// the page are [data-view-pane] of the switch's id ([data-view-group]). The
// view is the hash of the pane while it is open, see dayHash.
function showView(key) {
    if (!/^[\w-]+$/.test(key)) return null;
    var button = document.querySelector('[data-view-switch] [data-view="' + key + '"]');
    if (!button) return null;
    var viewSwitch = button.closest("[data-view-switch]");
    viewSwitch.querySelectorAll("[data-view]").forEach(function(other) {
        other.classList.toggle("active", other === button);
        other.setAttribute("aria-pressed", other === button ? "true" : "false");
    });
    document.querySelectorAll('[data-view-group="' + viewSwitch.id + '"]').forEach(function(pane) {
        pane.hidden = pane.dataset.viewPane !== key;
    });
    return button;
}
document.addEventListener("click", function(event) {
    var button = event.target.closest("[data-view-switch] [data-view]");
    if (!button) return;
    currentView = button.dataset.view;
    showView(currentView);
    history.replaceState(history.state, "", "#" + currentView);
});
// After the plan came or was fetched again its view is the one chosen. The
// hash only follows while the plan is the open pane.
function keepView() {
    var button = currentView && showView(currentView);
    if (!button) return;
    var pane = button.closest(".tab-pane");
    if (pane && !pane.classList.contains("active")) return;
    if (location.hash !== "#" + currentView) {
        history.replaceState(history.state, "", "#" + currentView);
    }
}
document.addEventListener("DOMContentLoaded", keepView);
window.addEventListener("hashchange", function() {
    var hash = location.hash.slice(1);
    // A pane without views, e.g. the orders, keeps the view of the plan.
    var pane = dayPaneOf(hash);
    if (pane === hash && !document.getElementById(pane).dataset.paneViews) return;
    currentView = hash;
    keepView();
});
document.addEventListener("htmx:after:swap", keepView);
document.addEventListener("htmx:after:history:push", keepView);

document.addEventListener("click", function(event) {
    if (event.target.closest("[data-print]")) window.print();
});

// A row of a list opens its entry, the target of the link in its first cell.
// That link stays for the keyboard, screen readers and "open in new tab".
// Links, buttons and the ⋮ menu in the row keep their own click, and a click
// that ends a selection of text opens nothing.
document.addEventListener("click", function(event) {
    var row = event.target.closest(".list-table tbody tr");
    if (!row) return;
    if (event.target.closest("a, button, input, select, textarea, label, .dropdown, [data-bs-toggle]")) return;
    if (event.defaultPrevented || event.button !== 0) return;
    if (window.getSelection && String(window.getSelection())) return;
    var link = row.querySelector("td:first-child a[href]");
    if (!link) return;
    if (event.metaKey || event.ctrlKey) {
        window.open(link.href, "_blank");
    } else {
        window.location.assign(link.href);
    }
});

// Pickup emails: "Send" and "View" of an email in the list open the panel
// under its row, "Cancel" and "Close" in it close it again. The email in the
// panel is fetched when it first opens. Under a draft is the button that
// sends it: what goes out is seen before it goes.
document.addEventListener("click", function(event) {
    var toggle = event.target.closest("[data-reminder-preview-toggle], [data-reminder-preview-open]");
    if (!toggle) return;
    event.preventDefault();
    var preview = document.getElementById(toggle.getAttribute("aria-controls"));
    preview.hidden = !preview.hidden;
    document.querySelectorAll('[aria-controls="' + preview.id + '"][aria-expanded]').forEach(function(button) {
        button.setAttribute("aria-expanded", preview.hidden ? "false" : "true");
    });
    if (preview.hidden) return;
    var lazy = preview.querySelector("[hx-get]");
    if (lazy) lazy.dispatchEvent(new Event("reminder-open"));
    if (toggle.hasAttribute("data-reminder-preview-open")) {
        var send = preview.querySelector(".reminder-send-confirm .btn-primary");
        if (send) send.focus({ preventScroll: true });
        preview.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
});

// Pickup emails: the editor's send button names how many orders get the
// email, from the numbers on the recipients (data-orders). Ticking a point
// of sale chooses "Single points of sale". The server counts again when it
// is sent.
function countReminderRecipients(form) {
    var all = form.querySelector("#recipients-all");
    var count = 0;
    if (all.checked) {
        count = Number(all.dataset.orders);
    } else {
        form.querySelectorAll('input[name="points"]:checked').forEach(function(point) {
            count += Number(point.dataset.orders);
        });
    }
    var label = form.querySelector("#reminder-send .action-label");
    if (label) {
        label.textContent = count === 1 ? form.dataset.sendOne : form.dataset.sendMany.replace("__count__", count);
    }
}
document.addEventListener("change", function(event) {
    var form = event.target.closest(".reminder-editor[data-send-many]");
    if (!form || !event.target.closest("[data-reminder-recipients]")) return;
    if (event.target.name === "points" && event.target.checked) {
        form.querySelector("#recipients-points").checked = true;
    }
    countReminderRecipients(form);
});

// Pickup emails: "New email" and the chip of a
// point of sale with open orders ([data-reminder-new]) open the editor of a
// new email above the table in place, the chip with its point chosen
// (data-points). It is on the page from the start, hidden,
// so its text editor is ready. While a draft is edited the page has no such
// editor and the links load the page with it open. "Cancel" closes it again
// in place while nothing was changed in it, and reloads the page otherwise,
// so no half written text comes back when it is opened next.
function openNewReminder(trigger) {
    var panel = document.querySelector('#reminder-editor[data-mode="new"]');
    if (!panel) return false;
    var form = panel.querySelector("form");
    var points = (trigger.dataset.points || "").split(" ").filter(Boolean);
    var all = form.querySelector("#recipients-all");
    var some = form.querySelector("#recipients-points");
    all.checked = !points.length;
    if (some) some.checked = points.length > 0;
    form.querySelectorAll('input[name="points"]').forEach(function(point) {
        point.checked = points.indexOf(point.value) !== -1;
    });
    countReminderRecipients(form);
    panel.hidden = false;
    document.body.dispatchEvent(new Event("reminder-preview"));
    panel.scrollIntoView({ block: "start", behavior: "smooth" });
    return true;
}
document.addEventListener("click", function(event) {
    var trigger = event.target.closest("[data-reminder-new], #reminder-new");
    if (trigger && openNewReminder(trigger)) {
        event.preventDefault();
        return;
    }
    var cancel = event.target.closest("#reminder-editor-cancel");
    var panel = cancel && cancel.closest('#reminder-editor[data-mode="new"]');
    if (panel && !panel.dataset.changed) {
        event.preventDefault();
        panel.hidden = true;
        if (new URLSearchParams(location.search).has("new")) {
            history.replaceState(history.state, "", location.pathname);
        }
    }
});
// Typing into the text editor shows as beforeinput, a placeholder as paste.
["input", "beforeinput", "paste"].forEach(function(type) {
    document.addEventListener(type, function(event) {
        var panel = event.target.closest && event.target.closest("#reminder-editor");
        if (panel && !event.target.closest("[data-reminder-recipients]")) panel.dataset.changed = "1";
    }, true);
});

// Pickup emails: a placeholder goes in at the cursor of the subject or the
// text, whichever was used last. The chips keep the focus where it is. The
// text gets it as a paste, which Draftail handles like any pasted text,
// typing it would confuse the editor in an empty line.
var placeholderField = null;

document.addEventListener("focusin", function(event) {
    if (!document.querySelector(".reminder-tags")) return;
    if (event.target.id === "id_subject" || event.target.closest(".DraftEditor-root")) {
        placeholderField = event.target;
    }
});
document.addEventListener("mousedown", function(event) {
    if (event.target.closest("[data-insert]")) event.preventDefault();
});
document.addEventListener("click", function(event) {
    var tag = event.target.closest("[data-insert]");
    if (!tag) return;
    var text = tag.dataset.insert;
    var field = placeholderField || document.querySelector(".reminder-editor [contenteditable=true]");
    if (!field) return;
    if (document.activeElement !== field) field.focus();
    if (field.setRangeText) {
        field.setRangeText(text, field.selectionStart, field.selectionEnd, "end");
        field.dispatchEvent(new Event("input", { bubbles: true }));
    } else {
        var data = new DataTransfer();
        data.setData("text/plain", text);
        var paste = new Event("paste", { bubbles: true, cancelable: true });
        Object.defineProperty(paste, "clipboardData", { value: data });
        field.dispatchEvent(paste);
    }
    document.body.dispatchEvent(new Event("reminder-preview"));
});

// Delivery bill: the name filter hides the orders of other customers and the
// points of sale without a match. It runs again after a swap, e.g. when the
// orders of a point of sale are ticked as picked up.
function normalizeName(text) {
    return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\s+/g, " ").trim().toLowerCase();
}
// Production day: the orders list is narrowed in the browser, by text as
// you type and by the chosen point of sale, both at once. The field names
// its pane (data-filter). In the pane the rows are [data-filter-row],
// matched on their [data-filter-text] or else on all of their text, in
// groups ([data-filter-group]) of one point of sale each ([data-pickup]).
// The chips ([data-pickup-chip], empty for all) choose the point, or a
// dropdown ([data-pickup-select]) when a day has many points. While a
// point is chosen, [data-pickup-only] of that point show ("all" when none
// is chosen), the printed delivery bill ([data-pickup-section]) only has
// that point. [data-filter-empty] says that nothing matches. The chosen
// point is kept in the URL (?pickup=), so a reload, a bookmark of a tablet
// at one point and switching the day keep it.
var currentPickup = new URLSearchParams(location.search).get("pickup") || "";

function filterRows(scope) {
    var input = scope.querySelector("input[data-filter]");
    var query = input ? normalizeName(input.value) : "";
    var chips = scope.querySelectorAll("[data-pickup-chip]");
    var select = scope.querySelector("[data-pickup-select]");
    var points = [].map.call(chips, function(chip) { return chip.dataset.pickupChip; })
        .concat(select ? [].map.call(select.options, function(option) { return option.value; }) : []);
    var pickup = points.indexOf(currentPickup) > -1 ? currentPickup : "";
    if (select) select.value = pickup;
    chips.forEach(function(chip) {
        var isActive = chip.dataset.pickupChip === pickup;
        chip.classList.toggle("active", isActive);
        chip.setAttribute("aria-pressed", isActive ? "true" : "false");
    });
    var matches = 0;
    scope.querySelectorAll("[data-filter-row]").forEach(function(row) {
        var group = row.closest("[data-pickup]");
        var parts = row.querySelectorAll("[data-filter-text]");
        var text = parts.length ? [].map.call(parts, function(el) { return el.textContent; }).join(" ") : row.textContent;
        var isMatch = (!pickup || !group || group.dataset.pickup === pickup) && normalizeName(text).includes(query);
        row.hidden = !isMatch;
        matches += isMatch ? 1 : 0;
    });
    scope.querySelectorAll("[data-filter-group]").forEach(function(group) {
        group.hidden = !group.querySelector("[data-filter-row]:not([hidden])");
    });
    scope.querySelectorAll("[data-pickup-only]").forEach(function(el) {
        el.hidden = el.dataset.pickupOnly !== (pickup || "all");
    });
    scope.querySelectorAll("[data-pickup-section]").forEach(function(el) {
        el.hidden = pickup !== "" && el.dataset.pickupSection !== pickup;
    });
    var empty = scope.querySelector("[data-filter-empty]");
    if (empty) empty.hidden = matches > 0;
    return pickup;
}
function keepPickup() {
    document.querySelectorAll("input[data-filter]").forEach(function(input) {
        var scope = document.querySelector(input.dataset.filter);
        if (!scope) return;
        // A day without the chosen point shows all of them, the choice
        // stays for the next day that has it.
        var pickup = filterRows(scope);
        if (!scope.querySelector("[data-pickup-chip], [data-pickup-select]")) return;
        var params = new URLSearchParams(location.search);
        if (pickup) {
            params.set("pickup", pickup);
        } else {
            params.delete("pickup");
        }
        var search = params.toString() ? "?" + params.toString() : "";
        if (search !== location.search) {
            history.replaceState(history.state, "", location.pathname + search + location.hash);
        }
    });
}
document.addEventListener("input", function(event) {
    if (event.target.matches && event.target.matches("input[data-filter]")) {
        filterRows(document.querySelector(event.target.dataset.filter));
    }
});
document.addEventListener("click", function(event) {
    var chip = event.target.closest("[data-pickup-chip]");
    if (!chip) return;
    currentPickup = chip.dataset.pickupChip;
    keepPickup();
});
document.addEventListener("change", function(event) {
    if (!event.target.matches || !event.target.matches("[data-pickup-select]")) return;
    currentPickup = event.target.value;
    keepPickup();
});
document.addEventListener("DOMContentLoaded", keepPickup);
// A swap brings the rows back, e.g. after marking a point as picked up, and
// htmx pushes the URL of another day without the point.
document.addEventListener("htmx:after:swap", keepPickup);
document.addEventListener("htmx:after:history:push", keepPickup);

// Calendar layer of the day pages: it opens under the date that opens it,
// across the width of the head of the page.
document.addEventListener("show.bs.modal", function(event) {
    if (event.target.id !== "day-calendar-modal") return;
    var head = document.querySelector(".day-head");
    var date = event.relatedTarget || document.querySelector(".day-picker-toggle");
    if (!head || !date) return;
    var across = head.getBoundingClientRect();
    var top = Math.max(8, date.getBoundingClientRect().bottom + 6);
    event.target.style.setProperty("--day-calendar-top", top + "px");
    event.target.style.setProperty("--day-calendar-left", across.left + "px");
    event.target.style.setProperty("--day-calendar-width", across.width + "px");
});

// Calendar layer of the day pages: choosing a day closes it, htmx swaps the
// page behind it or the browser loads the day.
document.addEventListener("click", function(event) {
    var modal = event.target.closest("#day-calendar-modal");
    if (modal && event.target.closest(".day-calendar-cell.has-day")) {
        bootstrap.Modal.getOrCreateInstance(modal).hide();
    }
});

// Popovers from hidden markup ([data-popover-tip]): the products of a day of
// the month calendar and of the next days of the dashboard, and a week of
// its chart. The content is the .day-calendar-tip inside, Bootstrap places
// it where there is room. Made on the first hover or focus, htmx swaps the
// months. Touch screens have no hover: a tap opens a day, a week of the
// chart ([data-popover-tap]) shows its popover on a tap and hides it on the
// next.
var TIP_SELECTOR = "[data-popover-tip]";
function makeTipPopover(element, trigger) {
    var tip = element.querySelector(".day-calendar-tip");
    if (!tip) return null;
    return bootstrap.Popover.getOrCreateInstance(element, {
        content: tip.innerHTML,
        html: true,
        trigger: trigger,
        placement: element.dataset.popoverPlacement || "bottom",
        fallbackPlacements: ["top", "bottom", "right", "left"],
        container: "body",
        customClass: "day-calendar-popover",
        // Without the fade a swap can dispose it at once, a fade still
        // running would end on a disposed popover.
        animation: false,
    });
}
["mouseover", "focusin"].forEach(function(type) {
    document.addEventListener(type, function(event) {
        // After a swap the focus can land on the document itself.
        if (!(event.target instanceof Element)) return;
        if (window.matchMedia("(hover: none)").matches) return;
        var element = event.target.closest(TIP_SELECTOR);
        if (!element || bootstrap.Popover.getInstance(element)) return;
        var popover = makeTipPopover(element, "hover focus");
        if (popover) popover.show();
    });
});
document.addEventListener("click", function(event) {
    if (!window.matchMedia("(hover: none)").matches) return;
    var element = event.target instanceof Element && event.target.closest("[data-popover-tap]");
    // One open at a time, a tap elsewhere closes it.
    document.querySelectorAll("[data-popover-tap]").forEach(function(other) {
        var popover = bootstrap.Popover.getInstance(other);
        if (popover && other !== element) popover.dispose();
    });
    if (!element || bootstrap.Popover.getInstance(element)) return;
    var popover = makeTipPopover(element, "click");
    if (popover) popover.show();
});
document.addEventListener("htmx:before:swap", function() {
    document.querySelectorAll(TIP_SELECTOR).forEach(function(element) {
        var popover = bootstrap.Popover.getInstance(element);
        if (popover) popover.dispose();
    });
});

// A field that asks for the focus once htmx swapped it in, like the one to
// add a task on the dashboard after adding one: the next one can be typed.
document.addEventListener("htmx:after:swap", function() {
    var field = document.querySelector("[data-focus-after-swap]");
    if (!field) return;
    field.removeAttribute("data-focus-after-swap");
    field.focus();
});

// Product form: the shop fields only for a product sold in the shop, the
// dough temperatures only for the others. The server renders the state the
// form starts with.
document.addEventListener("change", function(event) {
    if (event.target.id !== "id_is_sellable") return;
    var sellable = event.target.checked;
    event.target.form.querySelectorAll("[data-sellable-only]").forEach(function(el) {
        el.hidden = !sellable;
    });
    event.target.form.querySelectorAll("[data-not-sellable-only]").forEach(function(el) {
        el.hidden = sellable;
    });
});

// The modal opens once its content has arrived: opening it empty first makes
// it jump when the content comes, or shows the content of the step before.
var productionPlanModalPending = false;
document.addEventListener("click", function(event) {
    if (!event.target.closest("[data-production-plan-modal]")) return;
    var content = document.querySelector("#production-plan-modal .modal-content");
    if (content) content.innerHTML = "";
    productionPlanModalPending = true;
});
document.addEventListener("htmx:after:swap", function() {
    if (!productionPlanModalPending) return;
    var modal = document.getElementById("production-plan-modal");
    if (!modal || !modal.querySelector(".modal-content").children.length) return;
    productionPlanModalPending = false;
    bootstrap.Modal.getOrCreateInstance(modal).show();
});
// Production plan: the server closes the modal of a step tool (water
// temperature) once it is applied, with an HX-Trigger response header.
document.addEventListener("closeProductionPlanModal", function() {
    var modal = document.getElementById("production-plan-modal");
    var instance = modal && bootstrap.Modal.getInstance(modal);
    if (instance) instance.hide();
});

// Formsets with rows that can be added and removed: [data-formset] holds the
// rows, a <template data-formset-template> of the empty form and the buttons.
document.addEventListener('click', function (event) {
    var addButton = event.target.closest('[data-formset-add]');
    var removeButton = event.target.closest('[data-formset-remove]');
    if (addButton) {
        var formset = addButton.closest('[data-formset]');
        var total = formset.querySelector('[name="' + formset.dataset.formsetPrefix + '-TOTAL_FORMS"]');
        var template = formset.querySelector('[data-formset-template]');
        var holder = document.createElement('div');
        holder.innerHTML = template.innerHTML.replace(/__prefix__/g, total.value);
        total.value = parseInt(total.value, 10) + 1;
        formset.querySelector('[data-formset-rows]').appendChild(holder.firstElementChild);
    } else if (removeButton) {
        // The row stays in the form and is marked for deletion, so the
        // numbering of the other rows is kept.
        var row = removeButton.closest('[data-formset-row]');
        var deleteInput = row.querySelector('input[name$="-DELETE"]');
        if (deleteInput) {
            deleteInput.checked = true;
        }
        row.hidden = true;
    }
});

// A position of an order whose product is in production is locked (see
// CustomerOrderPositionForm): ticking "Change anyway" opens its quantity and
// its remove button. Without JavaScript the server still asks for the tick.
document.addEventListener('change', function (event) {
    var checkbox = event.target.closest('[data-confirm-change]');
    var row = checkbox && checkbox.closest('[data-position-locked]');
    if (!row) {
        return;
    }
    row.querySelectorAll('input[name$="-quantity"]').forEach(function (input) {
        input.readOnly = !checkbox.checked;
    });
    var removeButton = row.querySelector('[data-formset-remove]');
    if (removeButton) {
        removeButton.disabled = !checkbox.checked;
    }
});

// Lists of the workshop (workshop/list_base.html): the toolbar is a GET
// form that htmx sends while typing and on a change of a filter, the table
// under it is swapped and the URL pushed. Empty fields stay out of the URL.
// Where the filters are kept in a cookie (data-filters-kept) an empty query
// would bring the kept ones back, "reset-filters" drops them instead.
document.addEventListener("htmx:config:request", function(event) {
    var form = event.target.closest && event.target.closest(".list-toolbar");
    if (!form) return;
    var body = event.detail.ctx.request.body;
    if (!body || !body.getAll) return;
    var names = [];
    body.forEach(function(value, name) {
        if (names.indexOf(name) < 0) names.push(name);
    });
    names.forEach(function(name) {
        var filled = body.getAll(name).filter(function(value) { return value !== ""; });
        body.delete(name);
        filled.forEach(function(value) { body.append(name, value); });
    });
    if (!body.keys().next().done) return;
    if (form.hasAttribute("data-filters-kept")) body.append("reset-filters", "1");
});
document.addEventListener("htmx:after:history:push", function() {
    if (!document.querySelector(".list-toolbar")) return;
    if (/[?&]reset-filters/.test(location.search)) {
        history.replaceState(history.state, "", location.pathname);
    }
});
// The ⋮ menu of a row opens out of the table, which cuts off what is wider
// than itself.
function initRowMenus() {
    if (!window.bootstrap) return;
    document.querySelectorAll(".row-actions [data-bs-toggle='dropdown']").forEach(function(toggle) {
        bootstrap.Dropdown.getOrCreateInstance(toggle, {popperConfig: {strategy: "fixed"}});
    });
}
document.addEventListener("DOMContentLoaded", initRowMenus);
document.addEventListener("htmx:after:swap", initRowMenus);

// Product page: a picture or the video opens large in a layer, closing it
// stops the video.
document.addEventListener("click", function(event) {
    var thumb = event.target.closest && event.target.closest("[data-media-full]");
    var modal = document.getElementById("media-modal");
    if (!thumb || !modal || !window.bootstrap) return;
    var body = modal.querySelector("[data-media-body]");
    var media;
    if (thumb.dataset.mediaType === "video") {
        media = document.createElement("video");
        media.controls = true;
        media.autoplay = true;
    } else {
        media = document.createElement("img");
        media.alt = "";
    }
    media.src = thumb.dataset.mediaFull;
    body.replaceChildren(media);
    bootstrap.Modal.getOrCreateInstance(modal).show();
});
document.addEventListener("hidden.bs.modal", function(event) {
    if (event.target.id !== "media-modal") return;
    event.target.querySelector("[data-media-body]").replaceChildren();
});

// Tabs of a page ([data-hash-tabs]): the open tab is in the hash of the
// URL, so a reload, a link and the redirect after saving come back to it.
// The first tab has no hash.
document.addEventListener("shown.bs.tab", function(event) {
    var tabs = event.target.closest("[data-hash-tabs]");
    if (!tabs) return;
    var first = tabs.querySelector("[data-bs-target]");
    var hash = event.target === first ? "" : event.target.dataset.bsTarget;
    history.replaceState(history.state, "", location.pathname + location.search + hash);
});
document.addEventListener("DOMContentLoaded", function() {
    if (!location.hash || !window.bootstrap) return;
    document.querySelectorAll("[data-hash-tabs] [data-bs-target]").forEach(function(tab) {
        if (tab.dataset.bsTarget === location.hash) bootstrap.Tab.getOrCreateInstance(tab).show();
    });
});

// Forms with rows of products: the product is searched by typing. A row
// that is added gets the search once it is in the page (formset:added).
function initProductSearch(root) {
    if (!window.jQuery || !jQuery.fn.select2) return;
    jQuery(root).find(".form-row-product select").not(".select2-hidden-accessible").each(function() {
        var holder = this.closest("[data-product-placeholder]");
        jQuery(this).select2({
            width: "100%",
            language: "de",
            placeholder: holder ? holder.dataset.productPlaceholder : "",
            // The empty choice is the placeholder, not a line of the list.
            templateResult: function(option) { return option.id ? option.text : null; }
        });
    });
}
document.addEventListener("DOMContentLoaded", function() { initProductSearch(document); });
document.addEventListener("formset:added", function(event) {
    initProductSearch(event.detail.row);
    // The new row starts with its search open, ready to type.
    if (window.jQuery && jQuery.fn.select2) {
        jQuery(event.detail.row).find(".form-row-product select").select2("open");
    }
});
// select2 opens without the cursor in its search field with jQuery 3.6.
if (window.jQuery) {
    jQuery(document).on("select2:open", function() {
        var field = document.querySelector(".select2-container--open .select2-search__field");
        if (field) field.focus();
    });
}

// The calendar of the workshop's date fields (input[data-day-picker]),
// one setup for all of them. It marks the production days that exist, the
// element named by data-day-picker-days lists them as JSON:
// - data-day-picker="block": a list of days that can't be chosen again,
//   e.g. the date of a production day in its form.
// - data-day-picker="allow": a map of day to value, only these days can
//   be chosen and a hidden field beside the input gets the value, e.g. the
//   production day of a filter, which sends the pk of the day.
function initDayPickers() {
    if (!window.Datepicker) return;
    document.querySelectorAll("input[data-day-picker]").forEach(function(input) {
        if (input.datepicker) return;
        var source = document.getElementById(input.dataset.dayPickerDays || "");
        var days = source ? JSON.parse(source.textContent) : [];
        var allow = input.dataset.dayPicker === "allow";
        var hidden = allow ? input.parentNode.querySelector("input[type='hidden']") : null;
        function known(date) {
            var day = ("0" + date.getDate()).slice(-2) + "." + ("0" + (date.getMonth() + 1)).slice(-2) + "." + date.getFullYear();
            return allow ? Boolean(days[day]) : days.indexOf(day) >= 0;
        }
        new Datepicker(input, {
            format: "dd.mm.yyyy",
            language: "de",
            weekStart: 1,
            autohide: true,
            todayHighlight: true,
            clearBtn: allow,
            buttonClass: "btn",
            beforeShowDay: function(date) {
                if (allow) return known(date) ? {classes: "day-exists"} : false;
                return known(date) ? {enabled: false, classes: "day-taken"} : true;
            }
        });
        if (!hidden) return;
        input.addEventListener("changeDate", function() {
            var value = String(days[input.value] || "");
            if (hidden.value === value) return;
            hidden.value = value;
            hidden.dispatchEvent(new Event("change", {bubbles: true}));
        });
    });
}
document.addEventListener("DOMContentLoaded", initDayPickers);
document.addEventListener("htmx:after:swap", initDayPickers);
// A list of checkboxes with buttons that tick all of them or none
// (data-check-all names the checkboxes, data-check-value is empty for none).
document.addEventListener("click", function(event) {
    var button = event.target.closest && event.target.closest("[data-check-all]");
    if (!button) return;
    var form = button.closest("form") || document;
    form.querySelectorAll("input[type='checkbox'][name='" + button.dataset.checkAll + "']").forEach(function(box) {
        box.checked = Boolean(button.dataset.checkValue);
    });
});

// A filter of a list with too many choices to scroll through is searched by
// typing (data-typeahead). Its empty choice is the placeholder and the way
// to clear it. select2 changes the select with jQuery only, the toolbar
// listens for the change of the browser.
function initFilterSearch() {
    if (!window.jQuery || !jQuery.fn.select2) return;
    jQuery(".list-toolbar select[data-typeahead]").not(".select2-hidden-accessible").each(function() {
        var select = this;
        var empty = select.querySelector("option[value='']");
        jQuery(select).select2({
            width: "100%",
            language: "de",
            placeholder: empty ? empty.textContent : "",
            allowClear: true,
            templateResult: function(option) { return option.id ? option.text : null; }
        }).on("select2:select select2:clear", function() {
            select.dispatchEvent(new Event("change", {bubbles: true}));
        });
    });
}
document.addEventListener("DOMContentLoaded", initFilterSearch);
document.addEventListener("htmx:after:swap", initFilterSearch);
